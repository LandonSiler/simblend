# SPDX-License-Identifier: GPL-3.0-or-later
"""The pages of Sim Config that hold the settings of the scene: the simulation, the selected part, and how all of it looks.

What is used all the time is also in the sidebar. Everything else is only here, so that the sidebar stays short."""
import bpy

from . import check, chemistry, live, look, matter, model, models, pace, packs, proof, styles, sun, tags
from .guide import CYAN, WARM

GREEN, VIOLET, BLUE, AMBER = (0.1, 0.65, 0.55), (0.5, 0.42, 0.95), (0.12, 0.58, 0.95), (0.95, 0.62, 0.1)
SIM, PART, FLUID, POWER, LABELS = '@SIM', '@PART', '@FLUID', '@POWER', '@LABELS'
PAGES = {           # key: (name, one line, icon, color, whether it lies inside Look)
    SIM: ("Simulation", "Time, connections, the fluid, accuracy and files", 'SPEED', CYAN, False),
    PART: ("Selected Part", "Everything about the part that is selected in the scene", 'TARGET', GREEN, False),
    FLUID: ("Fluid", "How fluid looks in tanks and pipes", 'FLOW', BLUE, True),
    POWER: ("Electricity", "How power looks in batteries, cables and machines", 'VOLTS', AMBER, True),
    LABELS: ("Labels", "The values beside the parts in the 3D view, and what else is shown there", 'CHAT', VIOLET, True)}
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
    plain = {SIM: net, FLUID: net.look, POWER: net.power_look, LABELS: net.tags, 'NET': net}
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


def _do(text, operator, told="", **props):
    return 'BUTTON', text, operator, props, told


def _sets(key, *names):
    return [('SET', name, key) for name in names]


def plans(key):
    """The panels of a page: [(title, small title, icon, color, lines)]."""
    return {SIM: _simulation, PART: _part, FLUID: lambda: _style('FLUID'), POWER: lambda: _style('ELECTRIC'), LABELS: _labels}[key]()


def _simulation():
    scene = bpy.context.scene
    net, size = scene.flow_net, live.baked_size(scene)
    run = [('SET', 'live', SIM), _do("Calculate", 'flow_sim.run', "Calculated")]
    if net.live:
        run.append(_do("Restart from Zero", 'flow_sim.restart', "Started again"))
    if net.summary:
        run += [('TEXT', net.summary)] + ([('TEXT', live.progress(scene))] if net.live else [_do("Clear the Result", 'flow_sim.clear', "Cleared")])
    elif net.live and net.warnings:
        run.append(('TEXT', net.warnings))
    time = [('SET', "time_scale", SIM, "Time Scale")] + _sets(SIM, "run_length") + (_sets(SIM, "fit_most") if net.run_length == 'FIT' else []) \
        + (_sets(SIM, "record_inputs") if net.run_length != 'ENDLESS' else [])
    rows = check.rows(net)
    found = [('WARN', f"{name}: {text}" if name else text) for _serious, name, text in rows[:5]]
    if len(rows) > 5:
        found.append(('TEXT', f"And {len(rows) - 5} more"))
    if not rows:
        found = [('GOOD', "No weak points found")] if net.summary else [('TEXT', "Nothing to check yet")]
    return [
        ("Run", "実行", 'PLAY', GREEN, run),
        ("Circuit Check", "回路検査", 'WARNING', WARM if rows else GREEN, [*found, _do("Open the Check", 'flow_sim.check'), *_sets(SIM, "suggest")]),
        ("Time", "時間", 'SPEED', CYAN, time),
        ("For Calculate", "計算", 'TUNE', CYAN, [*_sets(SIM, "frame_start", "length", "substeps", "chem_steps")]
         + ([('WARN' if size > 500e6 else 'TEXT', f"Adds about {size / 1e6:,.0f} MB to the file")] if size > 50e6 else [])),
        ("Fluid", "流体", 'FLOW', BLUE, _sets(SIM, "liquid", *(("density", "viscosity") if net.liquid == 'CUSTOM' else ()))),
        ("Connections", "接続", 'LINKS', CYAN, _sets(SIM, "connect", "touch_distance", "contact_ohms", "follow", "mend") + _sets('PREFS', "auto_mesh")),
        ("Accuracy and Detail", "精度", 'TARGET', VIOLET, _sets(SIM, "live_accuracy", "detail", "particles", "memory")),
        ("Accuracy Check", "検証", 'CHECK', GREEN, _proof()),
        ("Speed", "速度", 'STATE', CYAN, _speed()),
        ("Files", "保存", 'BOOK', CYAN, [_do("Save as JSON", 'flow_sim.save_plan'), _do("Load JSON", 'flow_sim.load_plan'), _do("Save Numbers as CSV", 'flow_sim.export')])]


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


def _part():
    from . import FIELDS, LABELS as NAMED, MEASURED, bench, fields, readout
    obj, context = selected(), bpy.context
    if obj is None:
        return [("Nothing selected", "未選択", 'TARGET', GREEN, [('TEXT', "Select a mesh to see its settings here, or to make it a part.")])]
    part, key, net = obj.flow_part, f"{PART}:{obj.name}", context.scene.flow_net
    if bench.is_bench(obj):
        return [("On the Breadboard", "基板", 'PUZZLE', GREEN, [('TEXT', "Its settings are in the Electric tab, in the sidebar of the Breadboard."), _do("Open the Breadboard", 'flow_sim.bench')]),
                ("Right now", "現在値", 'STATE', CYAN, [('TEXT', line) for line in readout(context, obj)] or [('TEXT', "No values yet")])]
    role = [('SET', "role", key)]
    if len(context.selected_objects) > 1:
        role.append(_do("Copy to Other Selected", 'flow_sim.set_role', "Copied"))
    if part.role == 'NONE':
        return [("What it is", "種類", 'TARGET', GREEN, role)]
    if models.fitting(part.role):
        role.append(_do("Choose a Model", 'wm.call_menu', name="FLOW_MT_models"))
    if part.role == 'TANK' and (packs.behaviors() or part.behavior):
        found = packs.behaviors().get(part.behavior)
        role.append(_do(f"Extension: {found[1] if found else part.behavior or 'Plain Tank'}", 'wm.call_menu', name="FLOW_MT_behavior"))
    if part.role in {'TANK', 'SUPPLY'} and packs.packs():
        role.append(_do("Settings of Extensions", 'flow_sim.pack_settings'))
    now = [('TEXT', line) for line in readout(context, obj)] or [('TEXT', "No values yet. Connect it, and turn on Live or press Calculate")]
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
    half = (len(rows) + 1) // 2 if len(rows) > 6 else len(rows)
    out = [("Settings", "設定", 'TUNE', GREEN, rows[:half])]
    if rows[half:]:
        out.append(("More Settings", "詳細", 'TUNE', GREEN, rows[half:]))
    out += [("Right now", "現在値", 'STATE', CYAN, now), ("What it is", "種類", 'TARGET', GREEN, role)]
    if size:
        out.append(("Size of the mesh", "寸法", 'VOLUME', CYAN, size))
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
    return out


def _light(obj):
    scene = bpy.context.scene
    found, odd = sun.light(scene, obj, scene.frame_current), sun.needs_reading(scene)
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
    out = [("Style", "様式", 'STATE', tone, pick), ("Shape and Motion", "形状", 'FLOW' if not power else 'VOLTS', tone, shape), ("Color", "配色", 'TUNE', tone, _colors(net, now, key, power))]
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
    return [("Shown in the 3D view", "表示", 'TARGET', VIOLET, [('SET', name, 'NET', text) for name, text in (
                ("show_labels", "Labels"), ("see_through", "See-Through Parts"), ("show_field", "Contents"), ("show_particles", "Moving Pieces"), ("show_ground", "Ground"))]),
            ("Label Style", "様式", 'CHAT', VIOLET, pick), ("Which Values", "数値", 'TUNE', VIOLET, _sets(LABELS, "show") + slide("lines", "size") + _sets(LABELS, "icons", "graph", "by_unit", "pointer")),
            ("Charge", "充電", 'ENERGY', GREEN, _sets('NET', "charge_bar", "charge_text", "charge_model")),
            ("Text", "文字", 'BOOK', VIOLET, slide("title_size", "shadow") + _sets(LABELS, "bold", "capitals", "mono")),
            ("Card", "枠", 'COPY', VIOLET, slide("opacity", "corners", "edge", "glow", "padding", "gap") + _sets(LABELS, "marks", "bar")),
            ("Colors", "配色", 'STATE', VIOLET, _sets(LABELS, "title_color", "text_color", "back", "back_low", "edge_color", "chosen_color", "volts", "amps", "watts", "heat", "store", "fluid", "other"))]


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
