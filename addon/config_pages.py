# SPDX-License-Identifier: GPL-3.0-or-later
"""The pages of Sim Config that hold the settings of the scene: the simulation, the selected part, and how all of it looks.

What is used all the time is also in the sidebar. Everything else is only here, so that the sidebar stays short."""
import re

import bpy

from . import check, chemistry, clock, core, defaults, help_text, live, look, matter, model, models, pace, packs, proof, styles, sun, tags
from .guide import CYAN, WARM

GREEN, VIOLET, BLUE, AMBER = (0.1, 0.65, 0.55), (0.5, 0.42, 0.95), (0.12, 0.58, 0.95), (0.95, 0.62, 0.1)
SIM, PART, FLUID, POWER, LABELS = '@SIM', '@PART', '@FLUID', '@POWER', '@LABELS'
LINKS, VOLTS, WATER, CHEM, LOADS, EXACT, THEME = '@LINKS', '@VOLTS', '@WATER', '@CHEM', '@LOADS', '@EXACT', '@THEME'
STONE = (0.42, 0.5, 0.62)
PAGES = {           # key: (name, one line, icon, color, the list of the menu that it lies in)
    SIM: ("Simulation", "Start here: run it, choose how fast time passes, and see what is in your scene", 'PLAY', CYAN, ""),
    LINKS: ("Connections", "How parts find out that they belong together", 'LINKS', CYAN, 'sim'),
    VOLTS: ("Electricity", "Batteries, cables, lamps, motors: what pushes, carries and uses current", 'VOLTS', AMBER, 'sim'),
    WATER: ("Fluids", "Pumps, pipes and tanks: what flows and how thick it is", 'FLOW', BLUE, 'sim'),
    CHEM: ("Chemistry", "What happens when chemicals meet in a tank", 'CHEMICAL', VIOLET, 'sim'),
    LOADS: ("Structure", "Beams, columns and slabs: what presses on them and what holds them", 'BUILD', STONE, 'sim'),
    EXACT: ("Accuracy and Speed", "How careful the numbers are, and how much work that is for your computer", 'TARGET', GREEN, 'sim'),
    PART: ("Selected Part", "Everything about the part that is selected in the scene", 'PUZZLE', GREEN, ""),
    FLUID: ("Fluid Look", "How fluid looks in tanks and pipes. The numbers stay the same", 'FLOW', BLUE, 'look'),
    POWER: ("Electricity Look", "How power looks in batteries, cables and machines. The numbers stay the same", 'VOLTS', AMBER, 'look'),
    LABELS: ("Labels", "The values beside the parts in the 3D view, and what else is shown there", 'CHAT', VIOLET, 'look'),
    THEME: ("Theme and Windows", "The colors of the sim views, and where they open", 'PALETTE', CYAN, 'look')}
FIELDS = {          # the pages about one field: which types of parts belong to it, and the tab where they are worked on
    VOLTS: (model.ELECTRIC, "Open the Breadboard", 'flow_sim.bench', {}), WATER: (model.FLUID, None, None, None),
    CHEM: ({'TANK', 'SUPPLY', 'CELL'}, "Open the Chemistry Tab", 'flow_sim.chemistry', {}), LOADS: ((), "Open the Structure Tab", 'flow_sim.structure', {})}
SIDE = {            # the settings of a part that the sidebar has too: those that are changed often, or animated
    'GENERATOR': ("running", "volts"), 'BATTERY': ("volts", "fill"), 'CABLE': ("diameter",), 'SWITCH': ("closed",), 'LOAD': ("running", "volts", "watts"),
    'SUPPLY': ("psi",), 'TANK': ("fill", "celsius"), 'PIPE': ("diameter",), 'PUMP': ("running", "psi", "max_gpm"), 'VALVE': ("opened",), 'DRAIN': ("opening",),
    'RESISTOR': ("resistance",), 'CAPACITOR': ("microfarads", "rated_volts"), 'INDUCTOR': ("millihenries",), 'DIODE': ("diode_type",), 'LED': ("led_color", "led_count"),
    'FUSE': ("fuse_amps",), 'RELAY': ("coil_volts",), 'MOTOR': ("running", "volts", "watts", "motor_load"), 'SOLAR': ("use_world", "sunlight", "panel_watts"),
    'CONVERTER': ("running", "out_volts"), 'INVERTER': ("running", "ac_volts"), 'RECTIFIER': ("smoothing",), 'PWM': ("running", "duty", "khz"),
    'SENSOR': ("degrees", "lux", "inches", "motion", "moisture"), 'POTENTIOMETER': ("position",), 'TRANSISTOR': ("transistor_type",), 'BUZZER': ("volts",),
    'CELL': ("anode", "cathode"), 'MCU': ()}
OWN = ("own_density", "own_charge", "own_discharge", "own_efficiency", "own_again", "own_full")


def selected():
    """The mesh that the page of the selected part is about, or None."""
    obj = bpy.context.view_layer.objects.active
    return obj if obj and obj.type == 'MESH' and obj.select_get() else None


def own(key):
    """What has the settings that a line of a page names. A part and its rows are named too, so that typing never ends up in another one."""
    if key.startswith("EXT:"):
        from . import added
        return added.own(key)
    net = bpy.context.scene.flow_net
    plain = {FLUID: net.look, POWER: net.power_look, LABELS: net.tags, LOADS: bpy.context.scene.flow_loads, **dict.fromkeys((SIM, LINKS, VOLTS, WATER, CHEM, EXACT, 'NET'), net)}
    if key in plain:
        return plain[key]
    if key == 'PREFS':
        found = bpy.context.preferences.addons.get(__package__)
        return found.preferences if found else None
    kind, _colon, rest = key.partition(":")
    if kind == PART or key == PART:
        obj = bpy.data.objects.get(rest) if rest else selected()
        return obj.flow_part if obj else None
    index, _colon, name = rest.partition(":")
    if kind in {'REACTION', 'CHEMICAL'}:
        rows = net.reactions if kind == 'REACTION' else net.chemicals
    else:
        obj = bpy.data.objects.get(name)
        rows = getattr(obj.flow_part, {'LINK': "links", 'CONTENT': "contents", 'SOURCE': "sources"}[kind]) if obj else ()
    return rows[int(index)] if index.isdigit() and int(index) < len(rows) else None


def row(key):
    """What the frame of a page needs to know, as for an extension."""
    name, line, icon, _color, _look = PAGES[key]
    if key == PART:
        obj = selected()
        name = obj.name if obj else name
        line = _kind(obj) if obj else "Click a part in the 3D view or in the Network"
    return {'id': key, 'name': name, 'line': line, 'icon': icon, 'version': "", 'about': "", 'author': "", 'own': False, 'state': None}


def _kind(obj):
    from . import NAMES
    return NAMES.get(obj.flow_part.role, "Part") if obj.flow_part.role != 'NONE' else "An ordinary mesh"


def _about(role):
    from . import ROLES
    return next(text for key, _name, text in ROLES if key == role) + "."


def _do(text, operator, told="", **props):
    return 'BUTTON', text, operator, props, told


def _sets(key, *names):
    return [('SET', name, key) for name in names]


def plans(key):
    """The panels of a page: [(title, small title, icon, color, lines)]."""
    return {SIM: _simulation, LINKS: _links, VOLTS: _electricity, WATER: _fluids, CHEM: _chemistry, LOADS: _structure, EXACT: _accuracy, PART: _part, FLUID: lambda: _style('FLUID'), POWER: lambda: _style('ELECTRIC'), LABELS: _labels, THEME: _theme}[key]()


def explained(key):
    """Whether the settings of a page, or of one line on it, get a symbol and are explained."""
    return key[:1] == '@' or key in {'NET', 'PREFS'}


def _go(icon, title, note, page):
    return 'GO', icon, title, note, 'PAGE', page


VALUES = (('RIPPLE', "Range", r"from [-\d.]+ to .*"), ('CHEMICAL', "Acidity (pH)", r"pH .*"), ('TEMPERATURE', "Temperature", r"[-\d.,]+ F \(.*"), ('PRESSURE', "Pressure", r"[-\d.,]+ psi"),
          ('FLOW', "Flow", r"[-\d.,]+ gpm"), ('SPEED', "Speed", r"[-\d.,]+ ft/s"), ('VOLUME', "Holds", r"holds .*|[-\d.,]+ gal.*"), ('VOLTS', "Voltage", r"[-\d.,]+ [mk]?V( across)?( \(AC\))?"),
          ('AMPS', "Current", r"[-\d.,]+ [mk]?A"), ('WATTS', "Power", r"[-\d.,]+ [mk]?W"), ('HEAT', "Lost as heat", r"[-\d.,]+ [mk]?W lost"), ('VOLTS', "Conducts", r"conducts .*"),
          ('ENERGY', "Stored", r"[-\d.,]+ [mk]?Wh .*"), ('SUN', "Light", r"[-\d.,]+% light"), ('SPEED', "Speed", r"[-\d.,]+% speed"), ('VOLTS', "Voltage in", r"[-\d.,]+ [mk]?V (in|supply)"),
          ('VOLTS', "Voltage out", r"[-\d.,]+ [mk]?V (out|signal)"))


def _value(line):
    """A value of a part, with its symbol and its name where it is known."""
    for icon, name, form in VALUES:
        if re.fullmatch(form, line):
            return 'VALUE', icon, name, re.sub(r"^(holds|conducts|pH) | (across|lost|light|speed|in|supply|out|signal)\b", "", line)
    return 'TEXT', line


def _parts(field, count=5):
    """The parts of a field in the scene, each with its main value. A click selects it and shows its settings."""
    scene, roles = bpy.context.scene, FIELDS[field][0]
    from . import bench, readout
    found = [o for o in scene.objects if o.type == 'MESH' and o.flow_part.role in roles and not bench.is_bench(o)]
    if not found:
        return []
    active = bpy.context.view_layer.objects.active
    order = {'PIPE': 1, 'CABLE': 1}
    found.sort(key=lambda o: (o != active, order.get(o.flow_part.role, 0)))
    out = []
    for obj in found[:count]:
        values = readout(bpy.context, obj)
        if field == CHEM:
            values = [v for v in values if v[:2] == 'pH' or ' C)' in v or v[:9] == 'conducts '] or values
        out.append(('GO', SYMBOL.get(obj.flow_part.role, 'PUZZLE'), obj.name, ", ".join([_kind(obj), *values[:2]]), 'SELECT', obj.name))
    return out + ([('TEXT', f"And {len(found) - count} more")] if len(found) > count else [])


SYMBOL = {'GENERATOR': 'VOLTS', 'BATTERY': 'ENERGY', 'CABLE': 'LINKS', 'SWITCH': 'POWER', 'LOAD': 'WATTS', 'SUPPLY': 'PRESSURE', 'TANK': 'VOLUME', 'PIPE': 'NEXT', 'PUMP': 'CYCLE', 'VALVE': 'TUNE',
          'DRAIN': 'DOWN', 'RESISTOR': 'HEAT', 'CAPACITOR': 'ENERGY', 'INDUCTOR': 'COIL', 'DIODE': 'NEXT', 'LED': 'SUN', 'FUSE': 'SHIELD', 'RELAY': 'POWER', 'MOTOR': 'CYCLE', 'SOLAR': 'SUN',
          'CONVERTER': 'VOLTS', 'INVERTER': 'RIPPLE', 'RECTIFIER': 'RIPPLE', 'PWM': 'CLOCK', 'SENSOR': 'TARGET', 'POTENTIOMETER': 'TUNE', 'TRANSISTOR': 'CHIP', 'BUZZER': 'CHAT', 'MCU': 'CHIP', 'CELL': 'CHEMICAL'}


def _here(field, what, empty):
    """The panel with the parts of a field, or with how to begin."""
    _name, _line, icon, color, _where = PAGES[field]
    lines = _parts(field)
    if not lines:
        lines = [('TEXT', empty), _go('PUZZLE', "Make a Part", "Select a mesh and choose what it is", PART)]
    _roles, text, operator, props = FIELDS[field]
    return what, "部品", icon, color, [*lines, *([_do(text, operator, **props)] if text else [])]


def _counts():
    """How many parts of each field the scene has."""
    from . import loads
    scene = bpy.context.scene
    roles = [o.flow_part.role for o in scene.objects if o.type == 'MESH']
    return {**{key: sum(r in FIELDS[key][0] for r in roles) for key in (VOLTS, WATER)},
            CHEM: sum(len(o.flow_part.contents) > 0 or o.flow_part.role == 'CELL' for o in scene.objects if o.type == 'MESH' and o.flow_part.role in FIELDS[CHEM][0]), LOADS: len(loads.members(scene))}


PACES = ((1.0, "Real time"), (60.0, "A minute"), (600.0, "10 minutes"), (3600.0, "An hour"), (86400.0, "A day"))


def _span(seconds):
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            break
    else:
        size, name = 1, "second"
    amount = f"{seconds / size:.3g}"
    return f"{amount} {name}{'' if amount == '1' else 's'}"


def _simulation():
    scene = bpy.context.scene
    net, size = scene.flow_net, live.baked_size(scene)
    playing = clock.playing()
    run = [_do("Pause" if playing else "Play", 'flow_sim.play'), ('SET', 'live', SIM)]
    if clock.own(scene) and not playing:
        run += _sets(SIM, "look_back")
    if net.live:
        run.append(_do("Restart from Zero", 'flow_sim.restart', "Started again"))
    if net.summary:
        run += [('TEXT', net.summary)] + ([('TEXT', live.progress(scene))] if net.live else [_do("Clear the Result", 'flow_sim.clear', "Cleared")])
    elif net.live and net.warnings:
        run.append(('TEXT', net.warnings))
    many, notes = _counts(), {VOLTS: "Volts, amps and watts through cables and devices", WATER: "Pressure and flow through pipes and tanks",
                              CHEM: "pH, heat, gas and new chemicals in tanks", LOADS: "Whether beams and columns hold"}
    fields = [_go(PAGES[key][2], PAGES[key][0], f"{notes[key]}. " + (f"{many[key]} part{'s' * (many[key] != 1)} here" if many[key] else "None here yet"), key) for key in (VOLTS, WATER, CHEM, LOADS)]
    time = [('CHIPS', "Each second of playback is", [(text, abs(net.time_scale - pace_) < 1e-6 * pace_, 'PICK', (SIM, "time_scale", pace_)) for pace_, text in PACES]), *_sets(SIM, "time_scale"),
            ('TEXT', f"Now: 1 second of playback is {_span(net.time_scale)} in the simulation."), *_sets(SIM, "run_length"), *(_sets(SIM, "live_direct") if net.run_length == 'ENDLESS' else []), *(_sets(SIM, "fit_most") if net.run_length == 'FIT' else []),
            *(_sets(SIM, "record_inputs") if net.run_length != 'ENDLESS' else [])]
    rows = check.rows(net)
    found = [('WARN', f"{name}: {text}" if name else text) for _serious, name, text in rows[:5]]
    if len(rows) > 5:
        found.append(('TEXT', f"And {len(rows) - 5} more"))
    if not rows:
        found = [('GOOD', "No weak points found")] if net.summary else [('TEXT', "Looks for parts that would burn out, get no power or are not connected. Nothing to check yet.")]
    return [
        ("Run It", "実行", 'PLAY', GREEN, run),
        ("What It Works Out", "分野", 'STATE', CYAN, [('TEXT', "All four know about each other: a heater warms a tank, and a full tank weighs on its beam."), *fields]),
        ("How Fast Time Passes", "時間", 'CLOCK', CYAN, time),
        ("Find Problems", "回路検査", 'WARNING', WARM if rows else GREEN, [*found, _do("Open the Circuit Check", 'flow_sim.check'), *_sets(SIM, "suggest")]),
        ("Work It Out Ahead", "計算", 'TABLE', CYAN, [('TEXT', "In place of Live. Everything is worked out once and saved in the file, so that playback and renders are the same each time."),
                                                *_sets(SIM, "frame_start", "length"), _do("Calculate", 'flow_sim.run', "Calculated")]
         + ([('WARN' if size > 500e6 else 'TEXT', f"Adds about {size / 1e6:,.0f} MB to the file")] if size > 50e6 else [])),
        ("Files", "保存", 'BOOK', CYAN, [('TEXT', "JSON holds the whole setup, to share it or to edit it with other programs. CSV holds the numbers, for a spreadsheet."),
                                       _do("Save Setup as JSON", 'flow_sim.save_plan'), _do("Load Setup from JSON", 'flow_sim.load_plan'), _do("Save Numbers as CSV", 'flow_sim.export')])]


def _links():
    return [("How Parts Join", "接続", 'LINKS', CYAN, _sets(LINKS, "connect", "touch_distance")),
            ("When You Move or Delete", "追従", 'CYCLE', CYAN, _sets(LINKS, "follow", "mend")),
            ("New Parts", "追加", 'PLUS', GREEN, _sets('PREFS', "auto_mesh")),
            ("Links by Hand", "手動", 'TARGET', CYAN, [('TEXT', "Select two parts, the one that gives last, and link them. A link works over any distance."), _do("Link Selected to Active", 'flow_sim.link', "Linked"),
                                                    _go('PUZZLE', "Selected Part", "See and remove the links of one part", PART)])]


def _electricity():
    net = bpy.context.scene.flow_net
    return [_here(VOLTS, "In This Scene", "No electric parts yet. Turn a mesh into a battery, another one into a lamp, and let a cable touch both."),
            ("For All Connections", "接点", 'LINKS', AMBER, _sets(VOLTS, "contact_ohms")),
            ("Words to Know", "用語", 'BOOK', AMBER, [('FACT', "Volts (V)", "How strongly it is pushed, like water pressure"), ('FACT', "Amps (A)", "How much flows, like gallons in a minute"),
                                                          ('FACT', "Watts (W)", "How much work it does: volts times amps"), ('FACT', "Ohms", "How much something holds the current back")]),
            ("Sunlight", "日照", 'SUN', WARM, _sets(VOLTS, "full_sun")),
            ("How It Is Shown", "表示", 'EYE', AMBER, [('SET', "electric_color", 'NET', "Color Shows"), ('SET', "show_ground", 'NET', "Return Signs"), _go('VOLTS', "Electricity Look", "Styles, glow and motion", POWER)])]


def _fluids():
    net = bpy.context.scene.flow_net
    heavy, thick = (net.density, net.viscosity) if net.liquid == 'CUSTOM' else model.LIQUIDS[net.liquid]
    than = thick / model.LIQUIDS['WATER'][1]
    return [("The Fluid", "流体", 'FLOW', BLUE, [*_sets(WATER, "liquid", *(("density", "viscosity") if net.liquid == 'CUSTOM' else ())), ('FACT', "Weight", f"{heavy:,.4g} kg in a cubic meter"),
                                               ('FACT', "Thickness", "Like water" if 0.8 < than < 1.25 else f"{than:,.3g} times that of water")]),
            _here(WATER, "In This Scene", "No fluid parts yet. Turn a mesh into a supply, another one into a tank, and let a pipe touch both."),
            ("Words to Know", "用語", 'BOOK', BLUE, [('FACT', "psi", "How hard it is pushed. A house has about 50"), ('FACT', "gpm", "Gallons in a minute. A shower takes about 2"), ('FACT', "gal", "A US gallon, 3.8 liters")]),
            ("How It Is Shown", "表示", 'EYE', BLUE, [('SET', "fluid_color", 'NET', "Color Shows"), _go('FLOW', "Fluid Look", "Styles, waves and motion", FLUID)])]


def _chemistry():
    return [_here(CHEM, "Tanks in This Scene", "No tanks yet. Turn a mesh into a tank, and add chemicals to it."),
            ("Reactions", "反応", 'CHEMICAL', VIOLET, [*_sets(CHEM, "chem_library", "chem_steps"), _do("Write My Own Reactions", 'flow_sim.chemistry', page='@MINE')]),
            ("Words to Know", "用語", 'BOOK', VIOLET, [('FACT', "pH", "0 is a strong acid, 7 is neutral like water, 14 is a strong base"), ('FACT', "g/L", "Grams in each liter. Sea water has about 35 g/L of salt"),
                                                    ('FACT', "Unknown", "No reaction is known for this mix, so none is guessed")])]


def _structure():
    from . import loads
    scene = bpy.context.scene
    s, many = scene.flow_loads, len(loads.members(scene))
    text = f"{many} piece{'s' * (many != 1)} in this scene." if many else "No beams or columns yet. The Structure tab adds them, and fits them together."
    return [("In This Scene", "建物", 'BUILD', STONE, [('TEXT', text), _do("Open the Structure Tab", 'flow_sim.structure')]),
            ("What Presses on It", "荷重", 'WEIGHT', WARM, _sets(LOADS, "own_weight", "fluids", "side", *(("side_angle",) if s.side else ()))),
            ("The Ground", "地面", 'GROUND', GREEN, _sets(LOADS, "ground", *(("soil", "level") if s.ground else ()))),
            ("How It Is Shown", "表示", 'EYE', STONE, _sets(LOADS, "show", "wires", "auto_bend", *(() if s.auto_bend else ("bend",)), "metric")),
            ("Adding and Accuracy", "精度", 'TARGET', STONE, _sets(LOADS, "place", "detail"))]


def _accuracy():
    return [("How Careful", "精度", 'TARGET', GREEN, _sets(EXACT, "live_accuracy", "substeps")),
            ("How Much Is Drawn", "描画", 'EYE', CYAN, _sets(EXACT, "detail", "particles")),
            ("Fast Calculations", "高速", 'CHIP', GREEN, [*(_sets('PREFS', "native") if core.lib else []), ('GOOD' if core.lib and core.wanted else 'TEXT', core.text())]),
            ("Memory", "記憶", 'CHIP', CYAN, _sets(EXACT, "memory")),
            ("Can I Trust the Numbers?", "検証", 'CHECK', GREEN, _proof()),
            ("What Takes Time", "速度", 'SPEED', CYAN, [('TEXT', "What SimBlend cost Blender in the last seconds. Below 25 ms each, playback stays smooth."), *_speed()])]


def _proof():
    state = proof.now
    out = [('TEXT', "Compares over 200 results with handbooks and other programs, in a hidden Blender. Your scene is not touched."),
           ('TEXT', "Checking now, for about a minute") if state['busy'] else _do("Check the Numbers", 'flow_sim.proof', "Checking")]
    if state['fault']:
        out.append(('WARN', state['fault']))
    if state['rows']:
        rows = [r for r in state['rows'] if not r['limit']]
        good = sum(r['fine'] for r in rows)
        out.append(('GOOD' if good == len(rows) else 'WARN', f"{good} of {len(rows)} agree with their source"))
        out += [('TEXT', f"{r['what']}: {r['off']}") for r in [r for r in rows if not r['fine']][:4]]
        out.append(_do("Open Report", 'flow_sim.proof_open'))
    return out


def _speed():
    """What SimBlend has cost Blender in the last seconds, the largest first."""
    rows = sorted(pace.lately().items(), key=lambda one: -one[1][0] * one[1][1])[:6]
    if not rows:
        return [('TEXT', "Nothing has run in the last seconds")]
    return [('FACT', name, f"{mean:.1f} ms, longest {longest:.0f}") for name, (_often, mean, longest) in rows] \
        + [('TEXT', f"Uses {sum(often * mean for _name, (often, mean, _longest) in rows) / 10:.0f}% of Blender's time")]


KINDS = (("Gives electricity", ('GENERATOR', 'BATTERY', 'SOLAR')), ("Carries and switches it", ('CABLE', 'SWITCH', 'RELAY', 'TRANSISTOR', 'PWM', 'FUSE')), ("Uses it", ('LOAD', 'MOTOR', 'LED', 'BUZZER')),
         ("Changes it", ('CONVERTER', 'INVERTER', 'RECTIFIER', 'RESISTOR', 'CAPACITOR', 'INDUCTOR', 'DIODE', 'POTENTIOMETER')), ("Measures and controls", ('SENSOR', 'MCU')),
         ("Moves and holds fluid", ('SUPPLY', 'PUMP', 'PIPE', 'VALVE', 'TANK', 'DRAIN')), ("Electricity in a liquid", ('CELL',)), ("Nothing", ('NONE',)))


def _part():
    from . import FIELDS, LABELS as NAMED, MEASURED, ROLES, bench, fields, readout
    obj, context = selected(), bpy.context
    if obj is None:
        return [("Nothing selected", "未選択", 'TARGET', GREEN, [('TEXT', "Select a mesh to see its settings here, or to make it a part.")])]
    part, key, net = obj.flow_part, f"{PART}:{obj.name}", context.scene.flow_net
    if bench.is_bench(obj):
        return [("On the Breadboard", "基板", 'PUZZLE', GREEN, [('TEXT', "Its settings are in the Electric tab, in the sidebar of the Breadboard."), _do("Open the Breadboard", 'flow_sim.bench')]),
                ("Right Now", "現在値", 'STATE', CYAN, [('TEXT', line) for line in readout(context, obj)] or [('TEXT', "No values yet")])]
    kinds = {k: name for k, name, _text in ROLES}
    role = [('GO', SYMBOL.get(part.role, 'PUZZLE'), kinds[part.role], _about(part.role) + " Click to read more in the Parts Guide", 'DO', (key, "", 'flow_sim.guide', (('role', part.role),), "")) if part.role != 'NONE'
            else ('TEXT', "This is an ordinary mesh. Choose what it should be in the simulation.")]
    change = [('CHIPS', title, [(kinds[k], k == part.role, 'PICK', (key, "role", k)) for k in found]) for title, found in KINDS]
    if len(context.selected_objects) > 1:
        role.append(_do("Copy to Other Selected", 'flow_sim.set_role', "Copied"))
    if part.role == 'NONE':
        return [("What It Is", "種類", 'PUZZLE', GREEN, [*role, _go('BUILD', "A beam, a column or a slab", "These are added in the Structure tab", LOADS)]),
                ("Make It a Fluid Part", "流体", 'FLOW', BLUE, change[5:7]), ("Make It an Electric Part", "電気", 'VOLTS', AMBER, change[:5])]
    if models.fitting(part.role):
        role.append(_do("Choose a Model", 'wm.call_menu', name="FLOW_MT_models"))
    if part.role == 'TANK' and (packs.behaviors() or part.behavior):
        found = packs.behaviors().get(part.behavior)
        role.append(_do(f"Extension: {found[1] if found else part.behavior or 'Plain Tank'}", 'wm.call_menu', name="FLOW_MT_behavior"))
    if part.role in {'TANK', 'SUPPLY'} and packs.packs():
        role.append(_do("Settings of Extensions", 'flow_sim.pack_settings'))
    now = [_value(line) for line in readout(context, obj)] or [('TEXT', "No values yet. Connect it, and turn on Live or press Calculate")]
    now += [('WARN', text) for _serious, name, text in check.rows(net) if name == obj.name][:3]
    size = []
    if part.role in MEASURED:
        size = [('TEXT', part.measured or "Not measured yet"), _do("Measure Again", 'flow_sim.measure', "Measured")]
    rows = [('SET', name, key, NAMED.get((part.role, name))) for name in fields(part, FIELDS) if name != "sunlight" or not part.use_world]
    if part.role == 'CABLE' and part.metal == 'CUSTOM':
        rows += _sets(key, "resistivity")
    if part.role == 'BATTERY' and part.technology == 'CUSTOM':
        rows += _sets(key, *OWN)
    if part.role == 'PUMP' and part.powered:
        rows += [('SET', "volts", key, "Motor Voltage (V)"), ('SET', "watts_set", key)] + ([('SET', "watts", key, "Motor Watts")] if part.watts_set else [])
    if part.role in model.ELECTRIC and part.role != 'CAPACITOR':
        rows.append(_do("Step Down the Voltage", 'flow_sim.step_down'))
    out, left = [], list(rows)
    for title, jp, icon, line, names in help_text.GROUPS:
        mine = [r for r in rows if r[0] == 'SET' and r[1] in names and r[1] not in help_text.OWN_KIND.get(part.role, ())]
        if mine and len(rows) > 3:
            left = [r for r in left if r not in mine]
            out.append((title, jp, icon, GREEN, [('TEXT', line), *mine]))
    if left:
        out.insert(0, ("What It Does", "設定", 'TUNE', GREEN, left))
    out = [("What It Is", "種類", 'PUZZLE', GREEN, role), *out[:1], ("Right Now", "現在値", 'STATE', CYAN, now), *out[1:]]
    if size:
        out.append(("Measured from the Mesh", "計測", 'VOLUME', CYAN, size))
    if part.role == 'SOLAR' and part.use_world:
        out.append(("Light", "日照", 'HEAT', AMBER, _light(obj)))
    if part.role in {'TANK', 'SUPPLY'}:
        out.append(("Added Chemicals", "薬品", 'CHEMICAL', VIOLET, _contents(obj, part, net)))
    if part.role == 'TANK':
        rows = [('ROW', f"SOURCE:{k}:{obj.name}", (("chemical", 5), ("amount", 4), ("kind", 3)), ('flow_sim.edit_list', {'kind': 'SOURCE', 'index': k})) for k in range(len(part.sources))]
        out.append(("Sources and Uses", "出入", 'CYCLE', VIOLET, [
            ('TEXT', "What is added each hour. Below 0 takes it away."), *rows, _do("Add One", 'flow_sim.edit_list', kind='SOURCE', index=-1),
            _do("Load from a File", 'flow_sim.load_config'), _do("Save to a File", 'flow_sim.save_config')]))
    links = [('SET', "connect", key, "This Part Connects By")]
    if model.connect_mode(obj, net) == 'TOUCH' and part.links:
        links.append(('WARN', "Links are ignored in this mode"))
    links += [('ROW', f"LINK:{k}:{obj.name}", (("target", 1),), ('flow_sim.edit_list', {'kind': 'LINK', 'index': k})) for k in range(len(part.links))]
    out.append(("Connections", "接続", 'LINKS', CYAN, [*links, _do("Add Link", 'flow_sim.edit_list', kind='LINK', index=-1), _do("Link Selected to Active", 'flow_sim.link')]))
    out.append(("Make It Something Else", "変更", 'CYCLE', GREEN, change))
    return out


def _light(obj):
    scene = bpy.context.scene
    found, odd = sun.light(scene, obj, clock.frame(scene)), sun.needs_reading(scene)
    out = [('FACT', "Now", f"{found.share * 100:.{0 if found.share > 0.1 else 1}f}% of full sun")] + [('FACT', name, f"{share * 100:.1f}%") for name, share in found.sources[:4]]
    out += _sets('NET', "full_sun")
    if odd:
        out += [('TEXT', f"{odd[0]} moves by a constraint, driver or physics"),
                _do("Read the Light Again" if 'flow_sunlight' in obj else "Read the Light", 'flow_sim.read_light', "Read")]
    return out


def _contents(obj, part, net):
    from . import chem_view         # it takes the scroll bar from Sim Config
    out = [('ROW', f"CONTENT:{k}:{obj.name}", (("name", 6), ("grams", 4)), ('flow_sim.edit_list', {'kind': 'CONTENT', 'index': k})) for k in range(len(part.contents))]
    out = [('TEXT', "A formula or a name, and how many grams are in each liter."), *out, _do("Add One", 'flow_sim.edit_list', kind='CONTENT', index=-1)]
    grams = {matter.find(i.name.strip()) or i.name.strip(): i.grams for i in part.contents if i.grams > 0 and i.name.strip()}
    if len(grams) > 1 and net.chem_library:
        out += [('TEXT', line) for line in chem_view.glance(grams) or ("Working out what they do",)]
    return [*out, _do("See Its Chemistry", 'flow_sim.chemistry', page=PART)]


def _default(kind):
    """The buttons that say what new files begin with."""
    net, own = bpy.context.scene.flow_net, kind in defaults.chosen()
    same = defaults.is_default(net, kind)
    out = [('TEXT', ("New files begin with this look." if own else "New files begin with this look, the original one. Choose another one to set it as default.") if same else
            "New files begin with your default look, which is another one." if own else "New files begin with the original look.")]
    if not same:
        out += [_do("Set as Default", 'flow_sim.default', "New files begin with this look", kind=kind, action='SET'),
                _do("Use the Default Here", 'flow_sim.default', "This file has the default look", kind=kind, action='USE')]
    if own:
        out.append(_do("Restore the Original Default", 'flow_sim.default', "New files begin with the original look", kind=kind, action='FORGET'))
    return "Default for New Files", "初期設定", 'BOOK', GREEN, out


def _style(domain):
    """The page for the look of the fluid, or that of the electricity."""
    net, power = bpy.context.scene.flow_net, domain == 'ELECTRIC'
    now, key, result = net.power_look if power else net.look, POWER if power else FLUID, net.electric_carriers if power else net.fluid_carriers
    tone, known = AMBER if power else BLUE, styles.every(domain).get(now.style)
    changed = known is not None and look.differs(now, known)
    pick = []
    if not result or result.get('flow_kind') == 'CARRIERS':
        what = "the electricity" if power else "the fluid"
        pick.append(('TEXT', "Calculate again to use the styles" if result else f"Connect some parts to see {what}" if net.live else f"Turn on Live or press Calculate to see {what}"))
    pick.append(('CHIPS', "Ready-made" + (f" ({now.style}, changed)" if changed else ""), [(name, name == now.style, 'STYLE', (domain, name)) for name in styles.every(domain)]))
    pick.append(_do("Surprise Me", 'flow_sim.surprise', domain=domain))
    if changed:
        pick.append(_do("Undo Changes", 'flow_sim.reset_style', domain=domain))
    pick.append(_do("Save as a Style", 'flow_sim.save_style', domain=domain))
    if now.style in styles.saved(domain):
        pick.append(_do("Delete This Style", 'flow_sim.remove_style', domain=domain))

    def choices(name, title, but=(), names=None):
        return 'CHIPS', title, [((names or {}).get(i.identifier, i.name), i.identifier == getattr(now, name), 'PICK', (key, name, i.identifier))
                                for i in now.bl_rna.properties[name].enum_items if i.identifier not in but]
    shape = [choices("contents", "Inside batteries and cables" if power else "Inside tanks and pipes", names={'LIQUID': "Solid Glow"} if power else None),
             choices("movers", "Moving along", () if power else ('LIGHTNING', 'WAVES'), {'BUBBLES': "Sparks"} if power else None)]
    solid, dots, moves = now.contents == 'LIQUID', now.contents == 'DOTS', now.movers != 'NONE'

    def slide(*names):
        return [('SLIDE', name, key) for name in names]
    shape += slide("speed", *(("amount", "size") if moves else ()), *(("reach",) if now.movers in {'LIGHTNING', 'WAVES'} else ()), *(("aura", "heat", "photons") if power else ()))
    out = [("Style", "様式", 'STATE', tone, pick), ("Shape and Motion", "形状", 'FLOW' if not power else 'VOLTS', tone, shape), ("Color", "配色", 'TUNE', tone, _colors(net, now, key, power)), _default(domain)]
    if power:
        out.insert(3, ("Real Light", "照明", 'SUN', AMBER, _sets('NET', "real_lights", *(("light_size", "light_gain", "light_shadows") if net.real_lights else ()))))
    for title, jp, icon, use, names in (
            ("Surface", "水面", 'VOLUME', solid and not power, ("waves", "foam", "bubbles")),
            ("Pulses in Cables" if power else "Pulses in Pipes", "脈動", 'RIPPLE', solid, ("pulse", "pulse_spacing", "swell")),
            ("Dots", "粒子", 'STATE', dots, ("dot_size", "drift")),
            ("Moving Pieces", "流線", 'NEXT', moves or not solid or now.bubbles > 0, ((("length",) if now.movers == 'STREAKS' else ()) + ("piece_opacity", "piece_glow", "softness"))),
            ("Material", "質感", 'TUNE', True, ("opacity", "glow", "gloss") if solid else ("gloss",))):
        if use:
            out.append((title, jp, icon, tone, slide(*names)))
    return out


def _colors(net, now, key, power):
    if power:
        out = [('SET', "electric_color", 'NET', "Electricity Shows")]
        if net.electric_color == 'SIGNAL':
            return [*out, ('TEXT', "Same colors as on the oscilloscope")]      # one color for all would hide the signals
    else:
        out = [('SET', "fluid_color", 'NET', "Fluid Shows")]
        if net.fluid_color == 'CHEMICAL' and net.chemicals:
            out.append(('CHIPS', "Which one", [(c.name, c.name == net.color_chemical, 'PICK', ('NET', "color_chemical", c.name)) for c in net.chemicals]))
        if net.fluid_color in {'MIXTURE', 'CHEMICAL'}:
            if not net.chemicals:
                out.append(('TEXT', "Chemicals show up here after calculating"))
            elif len(net.chemicals) <= 40:
                out += [('SET', "color", f"CHEMICAL:{k}", c.name) for k, c in enumerate(net.chemicals) if net.fluid_color == 'MIXTURE' or c.name == net.color_chemical]
    return [*out, ('SLIDE', "tint", key)] + ([('SET', "tint_color", key)] if now.tint else [])


def _labels():
    net = bpy.context.scene.flow_net
    now, known = net.tags, tags.every().get(net.tags.style)
    changed = known is not None and tags.differs(now, known)
    pick = [('CHIPS', "Ready-made" + (f" ({now.style}, changed)" if changed else ""), [(name, name == now.style, 'TAGS', name) for name in tags.every()])]
    if changed:
        pick.append(_do("Undo Changes", 'flow_sim.tag_style', name=now.style))
    pick.append(_do("Save as a Style", 'flow_sim.tag_save'))
    if now.style in tags.saved():
        pick.append(_do("Delete This Style", 'flow_sim.tag_remove'))

    def slide(*names):
        return [('SLIDE', name, LABELS) for name in names]
    return [("Label Style", "様式", 'CHAT', VIOLET, pick), _default('LABELS'),
            ("Shown in the 3D view", "表示", 'TARGET', VIOLET, [('SET', name, 'NET', text) for name, text in (
                ("show_labels", "Labels"), ("see_through", "See-Through Parts"), ("show_field", "Contents"), ("show_particles", "Moving Pieces"), ("show_ground", "Ground"))]),
            ("Which Values", "数値", 'TUNE', VIOLET, _sets(LABELS, "show") + slide("lines", "size") + _sets(LABELS, "controls", "icons", "graph", "by_unit", "pointer")),
            ("Charge", "充電", 'ENERGY', GREEN, _sets('NET', "charge_bar", "charge_text", "charge_model")),
            ("Text", "文字", 'BOOK', VIOLET, slide("title_size", "shadow") + _sets(LABELS, "bold", "capitals", "mono")),
            ("Card", "枠", 'COPY', VIOLET, slide("opacity", "corners", "edge", "glow", "padding", "gap") + _sets(LABELS, "marks", "bar")),
            ("Colors", "配色", 'STATE', VIOLET, _sets(LABELS, "title_color", "text_color", "back", "back_low", "edge_color", "chosen_color", "volts", "amps", "watts", "heat", "store", "fluid", "other"))]


def _theme():
    """The page for the colors of the views and for their windows."""
    from . import desk, theming
    rows, chosen = theming.every(), theming.chosen()
    pick = [('CHIPS', "Theme", [(one['name'], key == chosen, 'PICK', ('PREFS', "theme", key)) for key, one in rows.items()]), ('TEXT', rows.get(chosen, {}).get('about') or "Your own theme"),
            _do("Load a File", 'flow_sim.theme_load'), _do("Save as a File", 'flow_sim.theme_save'), *([_do("Remove It", 'flow_sim.theme_remove')] if chosen.startswith('FILE:') else []),
            ('TEXT', "A file is a theme of SimBlend (.json) or a theme of Blender (.xml). To make your own, save one, change its colors in a text editor and load it.")]
    return [("Colors", "配色", 'PALETTE', CYAN, pick),
            ("Background", "背景", 'STATE', VIOLET, [*(_sets('PREFS', "scenery") if chosen == 'HOLOGRAM' else [('TEXT', "The theme has a background of its own. Hologram offers several.")]),
                                                   ('TEXT', "Behind the Breadboard, the Schematic and the Network."), *_sets('PREFS', "scenery_moves", "scenery_grid", "scenery_network")]),
            ("Windows", "窓", 'WINDOW', GREEN, [('TEXT', "The views have windows of their own. Each one can go to another screen, and is saved with your file."), *([_do("Open Sim View", 'flow_sim.open_view')] if not desk.inline() else []),
                                               *_sets('PREFS', "inline")])]


def reactions():
    """The panels of My Reactions in the Chemistry tab."""
    net = bpy.context.scene.flow_net
    out = [("How it works", "説明", 'BOOK', CYAN, [
        ('TEXT', "Write a reaction as HCl + NaOH -> NaCl + H2O. It runs in every tank that holds what is on its left."),
        ('TEXT', "Instant reactions happen as soon as the chemicals meet. The others have a rate, for amounts in mol/L and time in seconds."), *_sets('NET', "chem_library"),
        _do("Add a Reaction", 'flow_sim.edit_list', kind='REACTION', index=-1), _do("Add Starter Reactions", 'flow_sim.starters')])]
    for k, item in enumerate(net.reactions):
        key = f"REACTION:{k}"
        try:
            chemistry.parse(item.equation)
            fault = []
        except ValueError as err:
            fault = [('WARN', str(err))]
        out.append((f"Reaction {k + 1}", "反応", 'CHEMICAL', GREEN if item.use else (0.6, 0.68, 0.76), [
            ('ROW', key, (("equation", 1),), ('flow_sim.edit_list', {'kind': 'REACTION', 'index': k})), *fault, *_sets(key, "use", "instant", *(() if item.instant else ("rate",)))]))
    return out


def digest(rows):
    """What the lines of a page show right now. When it changes, the page is drawn again."""
    out = []
    for _title, _jp, _icon, _color, lines in rows:
        for one in lines:
            out.append(repr(one))
            if one[0] in {'SET', 'SLIDE', 'FIELD'}:
                out.append(_text(own(one[2]), one[1]))
            elif one[0] == 'ROW':
                out += [_text(own(one[1]), name) for name, _share in one[2]]
    return out


def _text(owner, name):
    value = getattr(owner, name, None)
    return tuple(value) if hasattr(value, '__len__') and not isinstance(value, (str, dict)) else getattr(value, 'name', value)


class FLOW_OT_native(bpy.types.Operator):
    bl_idname = "flow_sim.native"
    bl_label = "Choose"
    bl_description = "Choose an object or a color"
    bl_options = {'INTERNAL'}
    key: bpy.props.StringProperty(options={'HIDDEN'})
    name: bpy.props.StringProperty(options={'HIDDEN'})

    def invoke(self, context, _event):
        return context.window_manager.invoke_popup(self, width=240) if own(self.key) is not None else {'CANCELLED'}

    def execute(self, _context):
        return {'FINISHED'}

    def draw(self, _context):
        owner, layout = own(self.key), self.layout
        if owner is None:
            return
        prop = owner.bl_rna.properties[self.name]
        layout.label(text=prop.name)
        if prop.type != 'POINTER':
            layout.template_color_picker(owner, self.name, value_slider=True)
        layout.prop(owner, self.name, text="")


class FLOW_OT_pack_settings(bpy.types.Operator):
    bl_idname = "flow_sim.pack_settings"
    bl_label = "Settings of Extensions"
    bl_description = "What the extensions know about this part"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self, width=380)

    def execute(self, _context):
        return {'FINISHED'}

    def draw(self, context):
        obj = selected()
        if obj:
            self.layout.use_property_split = True
            for pack in packs.packs().values():
                pack.draw(self.layout, context, obj)


CLASSES = (FLOW_OT_native, FLOW_OT_pack_settings)
