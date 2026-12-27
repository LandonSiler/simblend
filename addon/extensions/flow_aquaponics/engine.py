# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs the aquaponics chemistry in the tanks of a Flow Network.

Amounts are in g/L here, so the molar mass of these substances is set to 1 and
Flow Network can treat them like any other chemical.
"""
import numpy as np

from .aquaponics import Library

LIBRARY = Library()
DATA = LIBRARY.data

# Share of the media's volume that water can fill. Claude's estimates.
VOID = {'volcanic_tuff': 0.5, 'bioballs': 0.95, 'expanded_clay': 0.5, 'river_gravel': 0.4,
        'moving_bed': 0.85, 'sand': 0.35, 'raft_and_roots': 1.0}
# Common formulas, as the ions or additives that the pH balance understands.
IONS = {'HCl': 'hydrochloric_acid', 'NaHCO3': 'sodium_bicarbonate', 'CaCO3': 'calcium_carbonate',
        'KOH': 'potassium_hydroxide', 'Ca(OH)2': 'calcium_hydroxide', 'NaCl': 'salt',
        'CaCl2': 'calcium_chloride', 'KNO3': 'potassium_nitrate', 'H3PO4': 'phosphoric_acid',
        'HNO3': 'nitric_acid', 'H2SO4': 'sulfuric_acid'}
READOUTS = (('ph', "pH", ""), ('ammonia_total', "ammonia", "mg/L N"),
            ('ammonia_toxic', "toxic ammonia", "mg/L N"), ('nitrite', "nitrite", "mg/L N"),
            ('nitrate', "nitrate", "mg/L N"), ('oxygen', "oxygen", "mg/L"),
            ('alkalinity_caco3', "alkalinity", "mg/L CaCO3"), ('phosphorus', "phosphorus", "mg/L"),
            ('potassium', "potassium", "mg/L"), ('iron', "iron", "mg/L"),
            ('solids', "solids with sludge", "mg/L"), ('fish_kg', "fish", "kg"),
            ('plants_kg', "plants, dry", "kg"), ('harvest_kg', "harvested, dry", "kg"))
KEYS = [r[0] for r in READOUTS]


def items(section, none=None):
    """Choices for a menu, from one section of the data."""
    rows = [(key, val['name'], "") for key, val in DATA[section].items()]
    return ([none] if none else []) + rows


def color(name):
    """Linear colour of a substance, from the hex value in the data."""
    text = DATA['species'][name]['color'].lstrip('#')
    srgb = [int(text[k:k + 2], 16) / 255 for k in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


def role_of(obj):
    """FISH_TANK, BIOFILTER, GROW_BED or an empty string."""
    pack, _, key = obj.flow_part.behavior.partition('.')
    return key if pack == 'aquaponics' else ''


class Engine:
    """Runs the water chemistry of every tank in one simulation."""

    readouts = READOUTS
    main = ('ammonia_total', 'nitrite', 'nitrate', 'oxygen')

    def __init__(self, sim, users):
        self.sim = sim
        species = DATA['species']
        self.mobile = [k for k, v in species.items() if v['mobile']]
        self.still = [k for k, v in species.items() if not v['mobile']]
        extra = []
        for part in users:
            rows = [item.name for item in part.obj.flow_part.contents]
            if part.role == 'TANK':
                rows += [item.chemical for item in part.obj.flow_part.sources]
            for name in map(str.strip, rows):
                if name and not self._known(name) and name not in extra:
                    extra.append(name)
        self.names = self.mobile + extra
        self.mass = [1.0] * len(self.names)
        self.extra = {n: k + len(self.mobile) for k, n in enumerate(extra)}
        if extra:
            sim.notes.append("Not part of the aquaponics chemistry, so only carried along: "
                             + ", ".join(extra))
        self.seen = {}
        self.settles = np.array([species[k]['settles'] for k in self.mobile] + [0.0] * len(extra))

    @staticmethod
    def _known(name):
        return name in DATA['species'] or name in DATA['additives'] or name in IONS \
            or name == 'NaOH'

    def _dose(self, contents, name, grams):
        if name in DATA['species']:
            contents[name] = contents.get(name, 0.0) + grams
        elif name == 'NaOH':
            contents['sodium'] = contents.get('sodium', 0.0) + grams * 22.990 / 39.997
        else:
            LIBRARY.dose(contents, IONS.get(name, name), grams)

    def _first(self, part, liters):
        """Grams of everything in the water a part starts with or supplies."""
        water_kind = part.obj.flow_aqua.water
        water = {} if water_kind == 'PURE' else LIBRARY.fill(water_kind, liters)
        for item in part.obj.flow_part.contents:
            name = item.name.strip()
            if self._known(name):
                self._dose(water, name, item.grams * liters)
        return water

    def starting(self, part):
        """Starting or supplied water, in g/L."""
        water = self._first(part, 1.0)
        out = np.array([water.get(k, 0.0) for k in self.mobile] + [0.0] * len(self.extra))
        for item in part.obj.flow_part.contents:
            if item.name.strip() in self.extra:
                out[self.extra[item.name.strip()]] += item.grams
        if part.role == 'TANK':
            liters = part.volume * 1000
            part.still = {k: water.get(k, 0.0) * liters for k in self.still}
        return out

    def kept(self, part):
        """Share of each substance that stays behind when water leaves."""
        return self.settles * part.obj.flow_aqua.keep_solids / 100

    def one_gram(self, name):
        """What one gram of a chemical adds. Only substances that travel are possible."""
        if name in self.extra:
            grams = {}
        elif self._known(name):
            grams = {}
            self._dose(grams, name, 1.0)
        else:
            return None
        out = np.array([grams.get(k, 0.0) for k in self.names])
        if name in self.extra:
            out[self.extra[name]] = 1.0
        return out

    def context(self, part):
        s, role = part.obj.flow_aqua, role_of(part.obj)
        out = {'aeration_per_hour': s.aeration, 'water_light_dli': s.water_light,
               'evaporation_l_per_day': s.evaporation}
        if role in {'BIOFILTER', 'GROW_BED'}:
            out['biofilter_m2'] = self._media_l(part) * DATA['media'][s.media]['area_m2_per_l']
            out['biofilter_maturity'] = s.maturity / 100
        if role == 'FISH_TANK':
            out.update(fish_preset=s.fish, fish_kg=s.fish_kg, feed_g_per_day=s.feed_g,
                       feed_preset="" if s.feed == 'AUTO' else s.feed,
                       biofilter_maturity=s.maturity / 100)
        if role == 'GROW_BED':
            out.update(plant_preset=s.plant, light_dli=s.light,
                       plant_m2=s.plant_m2 or part.footprint_mesh)
        return out

    @staticmethod
    def _media_l(part):
        return part.mesh_volume * 1000 * part.obj.flow_aqua.media_percent / 100

    def advance(self, part, volume, dt):
        """Let one vessel's fish, bacteria and plants live for dt seconds."""
        node, liters = part.nodes[0], volume * 1000
        if liters < 0.5:
            return volume
        s, count = part.obj.flow_aqua, len(self.mobile)
        row = self.sim.conc[node]
        contents = dict(part.still)
        contents.update(zip(self.mobile, (row[:count] * liters).tolist()))
        contents, report = LIBRARY.step(contents, liters, self.sim.scene.flow_aqua_water_temp, dt / 3600,
                                        self.context(part))
        left = max(report['volume_l'], 0.5)
        short = min(part.start_volume, part.capacity) * 1000 - left
        if s.top_up and short > 0:
            if s.top_up_water != 'PURE':
                for name, grams in LIBRARY.fill(s.top_up_water, short).items():
                    contents[name] += grams
            left += short
        row[:count] = [contents[k] / left for k in self.mobile]
        row[count:] *= liters / left
        part.still = {k: contents[k] for k in self.still}
        for item in report['warnings']:
            self.seen.setdefault((part.obj.name, item['id']), (self.sim.clock, item['text']))
        return left / 1000

    def report(self, parts):
        """One row of readouts per part. Parts without water chemistry give NaN."""
        rows = []
        for part in parts:
            row = dict.fromkeys(KEYS, np.nan)
            if part.role == 'SUPPLY' or part.role == 'TANK':
                c = self.sim.conc[part.nodes[0]]
                liters = part.volume * 1000 if part.role == 'TANK' else 1.0
                if liters >= 0.5:
                    grams = dict(zip(self.mobile, (c * liters).tolist()))
                    read = LIBRARY.readouts(grams, liters, self.sim.scene.flow_aqua_water_temp)
                    row.update({k: read[k] for k in KEYS if k in read})
            if part.role == 'TANK':
                role = role_of(part.obj)
                if role == 'FISH_TANK':
                    row['fish_kg'] = (part.still.get('fish_mass')
                                      or part.obj.flow_aqua.fish_kg * 1000) / 1000
                if role == 'GROW_BED':
                    row['plants_kg'] = part.still.get('plant_mass', 0) / 1000
                    row['harvest_kg'] = part.still.get('harvest_mass', 0) / 1000
            rows.append([row[k] for k in KEYS])
        return rows

    def alerts(self):
        """The first time each problem showed up."""
        return [f"Day {clock / 86400:.1f}, {name}: {text}"
                for (name, _id), (clock, text) in sorted(self.seen.items(), key=lambda x: x[1][0])]
