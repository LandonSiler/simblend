# SPDX-License-Identifier: GPL-3.0-or-later
"""Works out the chemistry of the library in every tank and pipe. No bpy.

Water is kept as whole families (all carbonate, all copper and so on). How a family is shared out, and with it the pH, follows
from the balance of charges, so acids and bases act through their ions alone. On top of that come solids that form and dissolve,
gases that bubble out, reactions that take time, and heat. All cells of the network are worked out side by side.
"""
import math
from types import SimpleNamespace

import numpy as np

from . import core, matter, nature
from .matter import AIR, CHEMICALS, FAMILIES, GASES, HEAT, LOOSE, METALS, SOLIDS

LN10, GASR, FARADAY = math.log(10), 8.314462618, 96485.332
CP = 4.184                      # kJ to warm a litre by one degree
ATM = 101325.0
ROOM = 20.0                     # degrees C around the tanks
EXTRA = ('~E', '~C', '~pH', '~R', '~G', '~B')       # energy in kJ/L, then what only the display needs
READOUTS = (('ph', "pH", ""), ('degrees', "at", "C"), ('gas_psi', "gas", "psi"), ('cloud', "solids afloat", "g/L"),
            ('settled', "settled", "g"), ('conduct', "conducts", "mS/cm"), ('fizz', "gas made", "L/min"))
KEYS = [r[0] for r in READOUTS]
DEEP = ('settled_share', 'solid_r', 'solid_g', 'solid_b', 'fizzing')      # for the looks, kept behind the readouts
SPEED = {'CaCO3': 6.0, 'CaSO4(H2O)2': 20.0, 'Ca5(PO4)3OH': 30.0, 'MgNH4PO4(H2O)6': 30.0, 'MgO': 8.0, 'Mg(OH)2': 3.0, 'Ca(OH)2': 3.0,
         'NaCl': 4.0, 'KNO3': 4.0, 'NaHCO3': 3.0, 'NH4Cl': 4.0, 'CuSO4(H2O)5': 6.0, 'Fe(OH)3': 1.5, 'Cu2(OH)2CO3': 6.0}     # seconds [E]
SLOW = {'CaCO3': 0.4, 'Ca5(PO4)3OH': 1.5, 'MgNH4PO4(H2O)6': 0.4, 'FeCO3': 0.6, 'MgCO3(H2O)3': 0.3}      # logs of excess that it takes to start a crystal [E]
SPEED.update(nature.SPEED)
SLOW.update(nature.SLOW)
GAS_HEAT = {'CO2': -393.5, 'NH3': -45.9, 'SO2': -582.6, 'H2S': -20.6, 'CH4': -74.6}       # of the gas, with the water that leaves its family
SINK = 2e-3                     # m/s that flakes sink [E]


def elements(name):
    """(atoms, charge) of a family by its first member, or of a solid."""
    if name in FAMILIES:
        return matter.bare(FAMILIES[name][0][0])
    return matter.chemistry.atoms(name) or {}, 0


def weigh(name):
    """g/mol of a family (by its first member), a solid or what else a mixture has."""
    if name in EXTRA:
        return 1.0
    if name in FAMILIES:
        return sum(matter.chemistry.ATOMS[k] * n for k, n in elements(name)[0].items())
    return 100.0 if name in LOOSE else matter.chemistry.molar_mass(name)


def closing(change):
    """(H+, water) that a change of families and solids needs, so that charge and oxygen stay in balance."""
    charge = sum(n * elements(k)[1] for k, n in change.items() if k not in LOOSE)
    oxygen = sum(n * elements(k)[0].get('O', 0) for k, n in change.items() if k not in LOOSE)
    return -charge, -oxygen


FAMILY_OF = matter.members()


def _solid_heat(name):
    """(families it becomes, enthalpy of dissolving, counted from the first member of each family)."""
    what, _h, k, heat = SOLIDS[name]
    out = {}
    for ion, n in what.items():
        out[FAMILY_OF[ion]] = out.get(FAMILY_OF[ion], 0) + n
        heat -= n * next(r[4] for r in FAMILIES[FAMILY_OF[ion]] if r[0] == ion)
    return out, heat


def formation(name):
    """Formation enthalpy of a family's first member or of a solid."""
    if name in HEAT:
        return HEAT[name]
    if name not in SOLIDS:
        return 0.0
    if not SOLIDS[name][0]:
        return SOLIDS[name][3]
    out, heat = _solid_heat(name)       # solid -> ions + H+ + water
    _h, water = closing({**out, name: -1})
    return sum(n * HEAT[k] for k, n in out.items()) + water * matter.WATER[0] - heat


def reaction_heat(change):
    """kJ that one round of a change takes in, before the families share themselves out anew."""
    return sum(n * formation(k) for k, n in change.items()) + closing(change)[1] * matter.WATER[0]


class Water:
    """The balances of a set of families, for many cells at once."""

    def __init__(self, names):
        rows = [(k, *row) for k, name in enumerate(names) for row in FAMILIES[name]]
        self.names, self.labels = names, [r[1] for r in rows]
        self.of = np.array([r[0] for r in rows], int)
        self.z, self.gave, self.logk, self.heat = (np.array([r[k] for r in rows], float) for k in (2, 3, 4, 5))
        self.first = np.array([rows.index(next(r for r in rows if r[0] == k)) for k in range(len(names))], int)
        self.sum = np.zeros((len(rows), len(names)))
        self.sum[np.arange(len(rows)), self.of] = 1
        self.at = {label: k for k, label in enumerate(self.labels)}
        self.conduct = np.array([matter.CONDUCT.get(label, 0.0) for label in self.labels])
        self.bend = np.array([matter.BEND.get(label, 0.0) for label in self.labels])
        pairs = [(self.at[a], self.at[b], *v) for (a, b), v in matter.PAIRS.items() if a in self.at and b in self.at]
        self.plus, self.minus = (np.array([p[k] for p in pairs], int) for k in (0, 1))
        self.hold, self.warmth = (np.array([p[k] for p in pairs], float) for k in (2, 3))
        self.zz = self.z[self.plus] + self.z[self.minus]        # charge of each pair
        self.first_of = self.z[self.first][self.of] ** 2 - self.z ** 2
        self.gave2 = self.gave ** 2
        # Every member, pair, H+ and OH- has a log that is a sum of the logs of the first members and of the pH: these are the sums
        n = len(names)
        self.sums = np.zeros((len(rows) + len(pairs) + 2, n + 1))
        self.sums[:len(rows), :n], self.sums[:len(rows), n] = self.sum, self.gave
        self.sums[len(rows):-2] = self.sums[self.plus] + self.sums[self.minus]
        self.sums[-2:, n] = -1, 1
        self.cross = np.einsum('si,sj->sij', self.sums, self.sums).reshape(len(self.sums), -1)
        self.which, self.own = np.concatenate((self.of, self.first, self.plus, self.minus)).astype(np.int32), np.concatenate((self.z, self.gave))
        self.to_plus, self.to_minus = (np.eye(len(rows))[k] for k in (self.plus, self.minus))

    def setup(self, celsius):
        """Constants at the temperature of every cell."""
        kelvin = np.clip(celsius, 0, 100) + 273.15
        self.shift = (1 / 298.15 - 1 / kelvin) * 1000 / GASR
        self.lnk = self.logk * LN10 + self.heat * self.shift[:, None]
        self.curve = (np.log(kelvin / 298.15) + 298.15 / kelvin - 1) * 1000 / GASR
        self.lnk += self.bend * self.curve[:, None]
        self.lnw = matter.WATER[1] * LN10 + matter.WATER[2] * self.shift + matter.BEND['H2O'] * self.curve
        self.lnp = self.hold * LN10 + self.warmth * self.shift[:, None]
        self.tied = np.zeros((len(celsius), len(self.z)))       # log of all of a member over what of it is alone
        self.strength(np.zeros(len(celsius)))

    def strength(self, ionic):
        self.now = ionic
        root = np.sqrt(np.clip(ionic, 0, 0.7))
        self.lng = -0.509 * LN10 * (root / (1 + root) - 0.3 * np.clip(ionic, 0, 0.7))      # Davies, for charge 1
        z = self.z
        self.base = self.lnk + self.lng[:, None] * self.first_of
        self.grip = self.lnp + self.lng[:, None] * (z[self.plus] ** 2 + z[self.minus] ** 2 - self.zz ** 2)

    def pick(self, rows):
        """The same for some of the cells."""
        out = object.__new__(Water)
        out.__dict__.update(self.__dict__, shift=self.shift[rows], curve=self.curve[rows], lnk=self.lnk[rows], lnw=self.lnw[rows], lng=self.lng[rows], base=self.base[rows], now=self.now[rows],
                            lnp=self.lnp[rows], grip=self.grip[rows], tied=self.tied[rows])
        return out

    def share(self, total, ph):
        """mol/L of every member, with what of it is in pairs."""
        w = self.base + LN10 * ph[:, None] * self.gave + self.tied
        w = np.exp(w - np.maximum.reduceat(w, self.first, axis=1)[:, self.of])
        return total[:, self.of] * w / np.add.reduceat(w, self.first, axis=1)[:, self.of]

    def plain(self, ph):
        """mol/L of H+ and OH-."""
        ln = -LN10 * ph - self.lng
        return np.exp(ln), np.exp(self.lnw + LN10 * ph - self.lng)

    def pairs(self, c):
        """mol/L of every pair of ions."""
        alone = c * np.exp(-self.tied)
        return np.exp(self.grip) * alone[:, self.plus] * alone[:, self.minus]

    def balance(self, total, guess=None):
        """The pH at which the charges cancel out, and mol/L of every member. A pair counts half with either ion, as their charges add up."""
        fast = core.water(self, total, guess, 0)
        if fast is not None:
            return fast
        if not len(self.hold):
            return self._charges(total, guess)
        most, force = total[:, self.of], np.exp(self.grip)
        if (force * np.maximum(most[:, self.plus], most[:, self.minus])).max(initial=0) < 1e-5:
            self.tied[:] = 0
            return self._charges(total, guess)
        # Newton on the logs of the first members and the pH together. What is looked for is the lowest point of a bowl, so it can't miss it.
        n = total.shape[1]
        ph = np.full(len(total), 7.0) if guess is None else np.clip(guess, -1.4, 15.4)
        whole, spot = np.maximum(total, 1e-30), np.arange(n + 1)
        w = self.base + LN10 * ph[:, None] * self.gave + self.tied
        top = np.maximum.reduceat(w, self.first, axis=1)
        logs = np.empty((len(total), n + 1))
        logs[:, :n] = np.log(whole) - top - np.log(np.add.reduceat(np.exp(w - top[:, self.of]), self.first, axis=1))
        logs[:, n] = LN10 * ph
        start = np.concatenate((self.base, self.grip + self.base[:, self.plus] + self.base[:, self.minus], -self.lng[:, None], (self.lnw - self.lng)[:, None]), axis=1)
        goal = np.concatenate((whole, (total @ self.z[self.first])[:, None]), axis=1)
        for _ in range(80):
            c = np.exp(np.minimum(start + logs @ self.sums.T, 50))
            slope = (c @ self.cross).reshape(-1, n + 1, n + 1)
            size = 1 / np.sqrt(slope[:, spot, spot])
            step = size * np.linalg.solve(slope * size[:, :, None] * size[:, None, :], ((goal - c @ self.sums) * size)[..., None])[..., 0]
            most = np.abs(step).max(axis=1)
            logs += step * np.minimum(1, 3 / np.maximum(most, 1e-30))[:, None]
            if most.max(initial=0) < 1e-6:
                break
        ph, alone = logs[:, n] / LN10, np.exp(self.base + logs @ self.sums[:len(self.of)].T)
        self.tied = np.log1p((force * alone[:, self.minus]) @ self.to_plus + (force * alone[:, self.plus]) @ self.to_minus)
        return ph, alone * np.exp(self.tied)

    def _charges(self, total, guess=None):
        n = len(total)
        low, high = np.full(n, -1.5), np.full(n, 15.5)
        ph = np.full(n, 7.0) if guess is None else np.clip(guess, -1.4, 15.4)
        for _ in range(60):
            c = self.share(total, ph)
            h, oh = self.plain(ph)
            off = c @ self.z + h - oh
            low, high = np.where(off > 0, ph, low), np.where(off > 0, high, ph)
            mean = np.add.reduceat(c * self.gave, self.first, axis=1)
            spread = np.add.reduceat(c * self.gave2, self.first, axis=1) - mean ** 2 / np.maximum(total, 1e-300)
            # Newton on a scale that flattens the curve far from the answer
            slope = LN10 * (spread.sum(axis=1) + h + oh)
            step = np.clip(off / np.maximum(slope, 1e-300), -2, 2)
            new = ph + step
            new = np.where((new >= low) & (new <= high), new, (low + high) / 2)
            near = np.abs(new - ph).max(initial=0) < 1e-6
            ph = new
            if near:
                break
        return ph, self.share(total, ph)

    def ionic(self, c, ph):
        h, oh = self.plain(ph)
        out = c @ self.z ** 2 + h + oh
        if len(self.hold):
            out = out + self.pairs(c) @ (self.zz ** 2 - self.z[self.plus] ** 2 - self.z[self.minus] ** 2)
        return 0.5 * out

    def solve(self, total, guess=None, ionic=None):
        """The balance with the ionic strength that follows from it. ionic: about what it was before."""
        if ionic is not None:
            self.strength(ionic)
        fast = core.water(self, total, guess, 4)
        if fast is not None:
            self.last = self.now
            return fast
        old = np.zeros(len(total)) if ionic is None else ionic
        for _ in range(4):
            ph, c = self.balance(total, guess)
            now, guess = self.ionic(c, ph), ph
            if np.abs(now - old).max(initial=0) < 1e-4:
                break
            self.strength(now)
            old = now
        self.last = old
        return ph, c

    def inner(self, c, ph):
        """kJ/L that the sharing out holds."""
        return c @ self.heat + self.pairs(c) @ self.warmth + self.plain(ph)[1] * matter.WATER[2]


class Reactor:
    """Runs the chemistry of one simulation. It has the same methods as the engine of an extension pack."""

    core = True
    readouts = READOUTS

    def __init__(self, sim, users, typed=()):
        """users: tanks and supplies. typed: (left, right, rate, instant) of the reactions that the user wrote."""
        self.sim, self.seen, self.wait, self.strong, self.ran, self.vented = sim, {}, 0.0, None, {}, {}
        self.vessels = {p.obj.name: p for p in sim.parts['FLUID'].values() if p.role == 'TANK'}
        start, self.odd = set(), []
        for part in users:
            s = part.obj.flow_part
            for name in [i.name for i in s.contents] + ([i.chemical for i in s.sources] if part.role == 'TANK' else []):
                start |= set(self._what(name.strip()))
        self.cells = [c for c in getattr(sim, 'electrodes', ()) if c.tanks[0]]
        start |= {'Carbonate', 'O2'}
        self.typed = [(_plain_side(l), _plain_side(r), 1e9 if now else rate, l) for l, r, rate, now in typed]
        for left, right, _k, _l in self.typed:
            start |= {k for k in (*left, *right) if k in LOOSE}
        reach = self._reach(start)
        self.families = [k for k in FAMILIES if k in reach]
        self.solids = [k for k in SOLIDS if k in reach]
        self.others = [k for k in (*LOOSE, *self.odd) if k in reach or k in self.odd]
        self.names = [*self.families, *self.solids, *self.others, *EXTRA]
        self.at = {k: n for n, k in enumerate(self.names)}
        self.nf, self.ns = len(self.families), len(self.solids)
        self.mass = [weigh(k) for k in self.names]
        self.water = Water(self.families)
        self.main = ()
        self.rules = [r for r in map(self._rule, matter.CLOCKED) if r] + [self._own(*row) for row in self.typed]
        self.rules = [r for r in self.rules if r]
        self.settling = [self._melt(k) for k in self.solids if SOLIDS[k][2] is not None]
        if 'Cl2' in self.at and 'Hypochlorite' in self.at:
            self.settling.append(self._hydrolysis())
        self.takes = np.array([matter.TAKES.get(k, (0, 0, 0)) for k in self.families + self.others], float).reshape(-1, 3)
        self.tint = np.array([matter.SOLID_COLOR.get(k, matter.WHITE) for k in self.solids], float).reshape(-1, 3)
        self.grams = np.array(self.mass[self.nf:self.nf + self.ns])
        self.watts, self.amps, self.fizz = {}, {}, {}
        self.poured = {}        # what each supply gives
        if self.odd:
            sim.notes.append("Not in the chemistry library, so only carried along: " + ", ".join(self.odd))

    # ---- what there is

    def _what(self, name):
        """What a chemical becomes in water: {family or solid: mol for each mol}."""
        known = matter.find(name)
        if known:
            return CHEMICALS[known][1]
        if name in FAMILY_OF:       # a bare ion comes along with a partner that does nothing
            z = matter.ONES[name]
            return {FAMILY_OF[name]: 1, **({'Cl-': z} if z > 0 and name != 'Ag+' else {'NO3-': z} if z > 0 else {'Na+': -z} if z else {})}
        if name and name != 'H2O' and name not in self.odd:
            self.odd.append(name)
        return {name: 1} if name and name != 'H2O' else {}

    def _molar(self, name):
        """g/mol of a chemical as people weigh it."""
        known = matter.find(name)
        if known in LOOSE:
            return 100.0
        if name in matter.ONES and not known:
            return sum(matter.chemistry.ATOMS[k] * n for k, n in matter.bare(name)[0].items())
        return matter.chemistry.molar_mass(known or name)

    def _reach(self, start):
        """Everything that can come about from what is there."""
        reach = set(start) - set(self.odd)
        rules = [(set(l) | {k for k in o if k in LOOSE}, set(r)) for _id, l, r, _k, _e, o, _m in matter.CLOCKED]
        rules += [({FAMILY_OF[i] for i in v[0]}, {k}) for k, v in SOLIDS.items() if v[2] is not None]
        rules += [({k}, {FAMILY_OF[i] for i in v[0]}) for k, v in SOLIDS.items() if v[2] is not None]
        rules += [(set(l), set(r)) for l, r, _k, _n in self.typed]
        rules += [({'Hypochlorite', 'Cl-'}, {'Cl2'})]
        if self.cells:
            reach |= {'H2', 'O2'}
            rules += [({k}, {'Cl2', 'Hypochlorite'}) for k in ('Cl-',)] + [({'I-'}, {'I2'}), ({'Fe2+'}, {'Fe3+'}), ({'Fe3+'}, {'Fe2+'})]
            rules += [({ion}, {metal}) for ion, metal in (('Cu2+', 'Cu'), ('Zn2+', 'Zn'), ('Fe2+', 'Fe'), ('Ag+', 'Ag'))]
            for cell in self.cells:
                metals = {matter.ELECTRODES[k][1] for k in cell.kinds} - {None}
                reach |= {matter.HALVES[m][0] for m in metals}
                if cell.tanks[1] is not cell.tanks[0]:
                    reach |= {'K+', 'NO3-'}
        while True:
            more = set().union(*(r for l, r in rules if l <= reach)) - reach
            if not more:
                return reach
            reach |= more

    def _change(self, change):
        out = np.zeros(len(self.names))
        for k, n in change.items():
            out[self.at[k]] += n
        return out

    def _rule(self, row):
        name, left, right, speed, energy, order, more = row
        if not all(k in self.at for k in {**left, **right, **{k: 1 for k in order if k not in {'H+', 'OH-'}}}):
            return None
        if 'balance' in more:       # that one settles, see _hydrolysis
            return None
        change = {k: right.get(k, 0) - left.get(k, 0) for k in {**left, **right}}
        return dict(id=name, change=self._change(change), speed=speed, energy=energy, proton=closing(change)[0], heat=reaction_heat(change),
                    order=[(self.at[k], n) for k, n in order.items() if k in self.at], acid=order.get('H+', 0), base=order.get('OH-', 0), more=more)

    def _own(self, left, right, rate, asked):
        """A reaction that the user typed. Nothing is known about its heat unless the library has all of it."""
        change = {k: right.get(k, 0) - left.get(k, 0) for k in {**left, **right}}
        change = {k: n for k, n in change.items() if abs(n) > 1e-9}
        if not change or not any(n < 0 for n in change.values()):
            return None             # the balance of the ions already does it
        known = all(k in FAMILIES or k in SOLIDS for k in change)
        order = [(self.at[k], n) for k, n in left.items() if change.get(k, 0) < 0]
        return dict(id='own', change=self._change(change), speed=rate, energy=0.0, proton=closing(change)[0] if known else 0.0,
                    heat=reaction_heat(change) if known else 0.0, order=order, acid=0, base=0, more={})

    def _melt(self, name):
        """A solid that dissolves until the water holds all that it can."""
        what, h, k, _heat = SOLIDS[name]
        if isinstance(k, dict):     # very soluble: go by the grams that water holds
            most = k['g'] / matter.chemistry.molar_mass(name)
            k, plain = sum(n * math.log10(n * most) for n in what.values()), True
        else:
            plain = False
        out, heat = _solid_heat(name)
        return dict(id=name, solid=self.at[name] - self.nf, change=self._change({**out, name: -1}), heat=heat, lnk=k * LN10, warm=SOLIDS[name][3], bend=matter.BEND.get(name, 0.0),
                    ions=[(self.water.at[i], n) for i, n in what.items()], h=h, plain=plain, tau=SPEED.get(name, 1.0), start=SLOW.get(name, 0.0) * LN10)

    def _hydrolysis(self):
        """Cl2 + H2O <-> HClO + H+ + Cl-."""
        change = {'Cl2': -1, 'Hypochlorite': 1, 'Cl-': 1}
        return dict(id='chlorine_water', solid=None, change=self._change(change), heat=reaction_heat(change), lnk=math.log(4.0e-4), warm=20.0, bend=0.0,
                    ions=[(self.water.at['HClO'], 1), (self.water.at['Cl-'], 1), (self.water.at['Cl2'], -1)], h=-1, plain=False, tau=0.1, start=0.0)

    # ---- the start, and what is added

    def warm(self, part):
        return float(getattr(part.obj.flow_part, 'celsius', ROOM))

    def starting(self, part):
        """The mixture that a part starts with or supplies."""
        if part.obj.name in self.poured:
            return self.poured[part.obj.name]
        row, still, air = np.zeros(len(self.names)), {}, part.role == 'TANK'
        litres = max(getattr(part, 'volume', 0.0) or 0.0, 0.0) * 1000
        for item in part.obj.flow_part.contents:
            name = item.name.strip()
            for k, n in self._what(name).items():
                amount = n * item.grams / self._molar(name)
                if k in METALS and air:
                    still[k] = still.get(k, 0.0) + amount * litres
                elif k in self.at:
                    row[self.at[k]] += amount
        cold = self.warm(part)
        for gas in AIR:
            family = GASES[gas][0]
            if gas != 'CO2' and family in self.at and not row[self.at[family]]:
                row[self.at[family]] = self._holds(gas, cold) * AIR[gas] * (1 - self._steam(cold))
        self.water.setup(np.array([cold]))
        ph, c = self.water.solve(row[None, :self.nf])
        apart = self._apart(part, cold)
        row[self.at['~E']] = CP * cold + (float(self.water.inner(c, ph)[0]) if apart is None else apart)
        row[self.at['~C']], row[self.at['~pH']] = cold, max(float(ph[0]), 0.0)
        if air:
            part.still = still
            still['gas air'] = (ATM + part.obj.flow_part.gas_psi * 6894.757) * max(part.capacity - part.volume, 0.0) / (GASR * (cold + 273.15))
        else:
            self.poured[part.obj.name] = row
        return row

    def _apart(self, part, cold):
        """The energy of the added chemicals as each has it alone in the water, so that pouring them together gives its heat. None with less than two."""
        contents = [(i.name.strip(), i.grams) for i in part.obj.flow_part.contents if i.grams > 0 and self._what(i.name.strip())]
        if len(contents) < 2:
            return None
        rows = np.zeros((len(contents) + 1, self.nf))       # the last is plain water
        for line, (name, grams) in zip(rows, contents):
            for k, n in self._what(name).items():
                if self.at.get(k, self.nf) < self.nf:
                    line[self.at[k]] += n * grams / self._molar(name)
        self.water.setup(np.full(len(rows), cold))
        ph, c = self.water.solve(rows)
        inner = self.water.inner(c, ph)
        self.water.setup(np.array([cold]))
        return float(inner[:-1].sum() - (len(contents) - 1) * inner[-1])

    def plain(self):
        """Water with nothing but air in it, which pipes start with."""
        row = np.zeros(len(self.names))
        for gas in AIR:
            if gas != 'CO2' and GASES[gas][0] in self.at:
                row[self.at[GASES[gas][0]]] = self._holds(gas, ROOM) * AIR[gas] * (1 - self._steam(ROOM))
        row[self.at['~E']], row[self.at['~C']], row[self.at['~pH']] = CP * ROOM + 1e-7 * matter.WATER[2], ROOM, 7.0
        row[self.at['~R']:self.at['~B'] + 1] = 0.55, 0.78, 0.92
        return row

    def kept(self, part):
        return np.zeros(len(self.names))

    def one_gram(self, name):
        """What a gram of a chemical adds. Its heat of dissolving comes along."""
        what = self._what(name)
        if not what or any(k not in self.at for k in what):
            return None
        out, known = self._change(what) / self._molar(name), matter.find(name)
        heat = CHEMICALS[known][3] if known else None
        if heat is not None and all(k in HEAT for k in what):
            water = -sum(n * elements(k)[0].get('O', 0) for k, n in what.items()) + (matter.chemistry.atoms(known) or {}).get('O', 0)
            out[self.at['~E']] = (heat - sum(n * HEAT[k] for k, n in what.items()) - water * matter.WATER[0]) / self._molar(name)
        return out

    @staticmethod
    def _holds(gas, celsius):
        """mol/L that water holds of a gas at 1 atm."""
        most, fall, bend = (*GASES[gas][2:], 0.0)[:3]
        kelvin = celsius + 273.15
        return most * np.exp(fall * (1 / kelvin - 1 / 298.15) + bend * (np.log(kelvin / 298.15) + 298.15 / kelvin - 1))

    @staticmethod
    def _steam(celsius):
        """Part of 1 atm that the vapor of water takes up (Magnus formula)."""
        return min(6.112e-3 / 1.01325 * math.exp(17.62 * celsius / (243.12 + celsius)), 1.0)

    # ---- one step

    def run(self, conc, volumes, dt):
        """React everywhere for dt seconds. volumes: m3 of water in each tank, by name. Changes conc in place."""
        self.wait += dt
        if self.wait < 0.035:       # shorter steps would not show
            return
        dt, self.wait = self.wait, 0.0
        tanks = [(p, p.nodes[0], volumes[name] * 1000) for name, p in self.vessels.items()]
        nf, ns, at, water = self.nf, self.ns, self.at, self.water
        total, solid = conc[:, :nf], conc[:, nf:nf + ns].copy()
        energy, warm = conc[:, at['~E']], conc[:, at['~C']]
        lying = np.zeros_like(solid)
        for part, cell, litres in tanks:
            if litres > 0.05:
                for k, amount in part.still.items():
                    if k in self.solids:
                        lying[cell, at[k] - nf] = amount / litres
        solid += lying
        whole = np.concatenate((total, solid, conc[:, nf + ns:]), axis=1)       # with what lies on the bottom
        for part, _cell, litres in tanks:
            if litres > 0.05:
                self._drive(part, whole, litres, dt)
        for part in self.sim.parts['FLUID'].values():
            for cell in ([part.nodes[0]] if part.role == 'SUPPLY' else ()):
                whole[cell] = self.sim._contents(part)
        water.setup(warm)
        ph, c = water.solve(whole[:, :nf], conc[:, at['~pH']], self.strong if self.strong is not None and len(self.strong) == len(conc) else None)
        ph = self._clock(whole, ph, dt)
        ph = self._settle(whole, ph, dt)
        for part, cell, litres in tanks:
            self._breathe(part, cell, litres, whole, ph, dt)
        ph, c = water.solve(whole[:, :nf], ph, water.last)
        self.strong = water.last
        heat = (whole[:, at['~E']] - water.inner(c, ph)) / CP
        boiling = heat > 100
        whole[:, at['~E']] -= np.where(boiling, (heat - 100) * CP, 0)       # steam takes the rest along
        heat = np.clip(heat, 0, 100)
        whole[:, at['~C']], whole[:, at['~pH']] = heat, np.maximum(ph, 0)
        np.maximum(whole, 0, out=whole)
        for part, cell, litres in tanks:
            if boiling[cell]:
                self._warn(part, 'boil', "The water boils. The simulation holds it at 100 C (212 F)")
            if litres <= 0.05:
                continue
            solids, sink = whole[cell, nf:nf + ns], 1 - math.exp(-dt * SINK / max(part.volume / part.footprint, 0.02))
            before = solid[cell]
            for k, name in enumerate(self.solids):
                now, down = solids[k], lying[cell, k]
                if name in METALS or name in {'MnO2', 'CaO'} and now <= before[k]:
                    down = now
                elif now < before[k]:
                    down *= now / before[k]
                afloat = (now - down) * (1 - sink)
                part.still[name] = (now - afloat) * litres
                solids[k] = afloat
        conc[:] = whole
        shine = self._colors(conc, ph)
        conc[:, at['~R']:at['~B'] + 1] = shine

    def _drive(self, part, whole, litres, dt):
        """Heat from heaters, loss to the room, and what electrodes make."""
        row, name, at = whole[part.nodes[0]], part.obj.name, self.at
        s = part.obj.flow_part
        area = 6 * (litres / 1000) ** (2 / 3)
        lost = 0.0 if getattr(s, 'insulated', False) else 10.0 * area * (row[at['~C']] - ROOM)
        # Written so that a long step ends at the room's temperature and not beyond it
        rate = 10.0 * area / (litres * CP * 1000)
        lost *= (1 - math.exp(-rate * dt)) / max(rate, 1e-30)
        row[at['~E']] += (self.watts.get(name, 0.0) * dt - lost) / 1000 / litres
        for cell in self.cells:
            for side, tank in enumerate(cell.tanks):
                if tank is part:
                    cell.make(self, side, row, litres, dt)

    def _acid(self, water, total, whole_h):
        """mol/L of H+ that can be taken before the water is neutral."""
        ph = np.full(len(total), 7.0)
        c = water.share(total, ph)
        h, oh = water.plain(ph)
        return np.maximum(-(c @ water.z + h - oh), 0) if whole_h else np.maximum(c @ water.z + h - oh, 0)

    def _clock(self, whole, ph, dt):
        """Reactions that take time. Each is solved at the end of the step, so it can't overshoot."""
        nf, water, moved = self.nf, self.water, False
        for rule in self.rules:
            use = -np.minimum(rule['change'], 0)
            idx = np.nonzero(use)[0]
            most = (whole[:, idx] / use[idx]).min(axis=1)
            for k, n in rule['order']:
                most = np.where(whole[:, k] > 1e-15, most, 0)
            live = np.nonzero(most > 1e-12)[0]
            if not len(live):
                continue
            if moved:
                ph, _c = water.balance(whole[:, :nf], ph)
                moved = False
            warm, acid = whole[live, self.at['~C']], ph[live]
            speed = rule['speed'] * np.exp(-rule['energy'] * 1000 / GASR * (1 / (warm + 273.15) - 1 / 298.15))
            more = rule['more']
            if 'hot' in more:
                speed = speed / (1 + np.exp(np.clip((warm - more['hot']) / 1.5, -50, 50)))
            speed = speed * self._window(more, acid)
            if 'salty' in more:
                speed = speed * (0.3 + 3 * np.clip(water.ionic(water.share(whole[:, :nf], ph), ph)[live], 0, 0.6))
            for k, n in more.get('half', {}).items():
                speed = speed / (n + whole[live, self.at[k]])
            for k, n in more.get('without', {}).items():
                around = 10 ** -acid if k == 'H+' else whole[live, self.at[k]] if k in self.at else 0.0
                speed = speed * n / (n + around)
            top = most[live]
            if rule['acid']:
                speed = speed * 10 ** (-acid * rule['acid'])
                if rule['proton'] < 0:
                    top = np.minimum(top, 0.7 * self._acid(water.pick(live), whole[live, :nf], True) / -rule['proton'])
            if rule['base']:
                speed = speed * np.exp(rule['base'] * (water.lnw[live] + LN10 * acid))
                if rule['id'] == 'al_lye':
                    top = np.minimum(top, 0.7 * self._acid(water.pick(live), whole[live, :nf], False))
            have = whole[live][:, [k for k, _n in rule['order']]]
            eat = rule['change'][[k for k, _n in rule['order']]]
            power = np.array([n for _k, n in rule['order']], float)
            lo, hi = np.zeros(len(live)), top
            if (speed * dt * np.prod(np.maximum(have, 0) ** power, axis=1) < 1e-13).all():
                continue
            for _ in range(36):
                x = (lo + hi) / 2
                less = dt * speed * np.prod(np.maximum(have + np.minimum(eat, 0) * x[:, None], 0) ** power, axis=1) > x
                lo, hi = np.where(less, x, lo), np.where(less, hi, x)
            x = (lo + hi) / 2
            if ('above' in more or 'below' in more) and x.max() > 1e-7:
                x = self._brake(rule, water.pick(live), whole[live, :nf], acid, x)
            whole[live] += x[:, None] * rule['change']
            whole[live, self.at['~E']] -= rule['heat'] * x
            np.maximum(whole[:, :nf + self.ns], 0, out=whole[:, :nf + self.ns])
            self.ran[rule['id']] = self.ran.get(rule['id'], 0.0) + float(x.sum())
            moved = True
        return water.balance(whole[:, :nf], ph)[0] if moved else ph

    @staticmethod
    def _window(more, ph):
        out = np.ones(len(ph))
        if 'above' in more:
            out = out / (1 + 10 ** np.clip(more.get('steep', 2) * (more['above'] - ph), -30, 30))
        if 'below' in more:
            out = out / (1 + 10 ** np.clip(more.get('steep', 2) * (ph - more['below']), -30, 30))
        return out

    def _brake(self, rule, water, total, ph, x):
        """Less of a reaction that would push the pH to where it stops by itself."""
        give, first = rule['change'][:self.nf], self._window(rule['more'], ph)
        reach = lambda share: self._window(rule['more'], water.balance(np.maximum(total + (x * share)[:, None] * give, 0), ph)[0]) / np.maximum(first, 1e-30)
        lo, hi = np.zeros(len(x)), np.ones(len(x))
        if (reach(hi) > 0.7).all():
            return x
        for _ in range(9):
            mid = (lo + hi) / 2
            more = reach(mid) > mid
            lo, hi = np.where(more, mid, lo), np.where(more, hi, mid)
        return x * lo

    def _excess(self, item, water, total, ph=None):
        """Log of how far the ions are beyond (above 0) or below what the water holds, and the pH."""
        ph, c = water.balance(total, ph)
        out = -item['lnk'] - item['warm'] * water.shift - item['bend'] * water.curve + item['h'] * LN10 * ph
        for k, n in item['ions']:
            out = out + n * (np.log(np.maximum(c[:, k], 1e-30)) - water.tied[:, k] + (0 if item['plain'] else water.lng * water.z[k] ** 2))
        return out, ph

    def _settle(self, whole, ph, dt):
        """Let solids form and dissolve, until the water holds just what it can."""
        nf = self.nf
        for item in self.settling:
            change, solid = item['change'], None if item['solid'] is None else nf + item['solid']
            give = change[:nf]
            eat = np.nonzero(give > 0)[0]
            back = (whole[:, eat] / give[eat]).min(axis=1)          # as much as can form
            forth = whole[:, solid] if solid is not None else (whole[:, :nf][:, np.nonzero(give < 0)[0]]).min(axis=1)
            some = np.nonzero((back > 1e-12) | (forth > 1e-12))[0]
            if not len(some):
                continue
            part = self.water.pick(some)
            off, at = self._excess(item, part, whole[some, :nf], ph[some])
            wait = np.where(forth[some] > 1e-9, 0.02, max(item['start'], 0.02))
            go = (off > wait) & (back[some] > 1e-12) | (off < -0.02) & (forth[some] > 1e-12)
            if not go.any():
                continue
            some, off, at = some[go], off[go], at[go]
            part = self.water.pick(some)
            lo, hi = np.where(off > 0, -back[some], 0), np.where(off > 0, 0, forth[some])      # amount that dissolves
            total = whole[some, :nf]
            # Halving, and in between a straight line through both ends, on which the end that stays counts half as much
            most, _ph = self._excess(item, part, np.maximum(total + hi[:, None] * give, 0), at)       # with all of it dissolved
            low, high = np.where(off > 0, -60.0, off), np.where(off > 0, off, most)
            lo = np.where(high < 0, hi, lo)
            for turn in range(20):
                x = np.where(turn % 3 == 2, (lo + hi) / 2, lo - low * (hi - lo) / np.maximum(high - low, 1e-12))
                now, at = self._excess(item, part, np.maximum(total + x[:, None] * give, 0), at)
                if np.all((np.abs(now) < 0.005) | (hi - lo < 1e-12)):
                    break
                under = now < 0
                high, low = np.where(under, high / 2, now), np.where(under, now, low / 2)
                lo, hi = np.where(under, x, lo), np.where(under, hi, x)
            x = x * (1 - math.exp(-dt / item['tau']))
            whole[some] += x[:, None] * change
            whole[some, self.at['~E']] -= item['heat'] * x
            np.maximum(whole[:, :nf + self.ns], 0, out=whole[:, :nf + self.ns])
            ph[some] = self.water.pick(some).balance(whole[some, :nf], at)[0]
        return ph

    def _breathe(self, part, cell, litres, whole, ph, dt):
        """Bubbles rise where the water holds more gas than it can, and the surface trades with what is above it."""
        name = part.obj.name
        self.fizz[name] = 0.0
        if litres <= 0.05:
            return
        row, water, s = whole[cell], self.water.pick(np.array([cell])), part.obj.flow_part
        warm, sealed = float(row[self.at['~C']]), self.sealed(part)
        room = max(part.capacity - litres / 1000, 0.002 * part.capacity)
        kelvin = warm + 273.15
        above = self.pressure(part) / ATM if sealed else 1.0
        steam = self._steam(warm)
        speed = 4e-5 if not s.stirred else 2e-4      # m/s, how fast a surface trades gas [E]
        trade = 1 - math.exp(-dt * speed * part.footprint / (litres / 1000))
        turns, burst = min(max(int(dt / 1.0), 1), 5), 1 - math.exp(-dt / 1.5)
        gone = 0.0
        for turn in range(turns):
            pushes = {}
            at_ph, c = water.balance(row[None, :self.nf], ph[cell:cell + 1])
            ph[cell] = at_ph[0]
            for gas, (family, member, *_k) in GASES.items():
                if family in self.families:
                    have = float(c[0, water.at[member]])
                    if have > 1e-12 or gas in AIR or sealed:
                        pushes[gas] = have, have / float(self._holds(gas, warm))
            push = steam + sum(p for _have, p in pushes.values())
            for gas, (have, p) in pushes.items():
                family = GASES[gas][0]
                outside = (part.still.get('gas ' + gas, 0.0) + AIR.get(gas, 0.0) * part.still.get('gas air', 0.0)) * GASR * kelvin / room / ATM \
                    if sealed else AIR.get(gas, 0.0) * (1 - steam)
                lost = 0.0
                if push > above * 1.02:
                    lost = have * (1 - above / push) * burst
                    self.vented[name, gas] = self.vented.get((name, gas), 0.0) + lost * litres
                    gone += lost
                if turn == 0:
                    lost += (have - lost - outside * float(self._holds(gas, warm))) * trade
                lost = min(lost, row[self.at[family]])
                row[self.at[family]] -= lost
                row[self.at['~E']] -= lost * (GAS_HEAT.get(gas, 0.0) - HEAT[family])
                if sealed:
                    key = 'gas ' + gas
                    part.still[key] = part.still.get(key, 0.0) + lost * litres
        self.fizz[name] = gone * litres * GASR * kelvin / ATM * 1000 / dt * 60      # L/min
        if sealed and self.pressure(part) > ATM + 15 * 6894.757 + max(s.gas_psi, 0) * 6894.757:
            self._warn(part, 'burst', "Gas from the chemistry puts more than 15 psi on it. A real vessel could burst, so leave it open to the air")

    # ---- gas on top

    def sealed(self, part):
        return bool(getattr(part.obj.flow_part, 'sealed', False))

    def pressure(self, part):
        """Pa of the gas above the water of a sealed tank, vacuum being 0."""
        room = max(part.capacity - part.volume, 0.002 * part.capacity)
        warm = float(self.sim.conc[part.nodes[0], self.at['~C']]) if self.sim.conc is not None else self.warm(part)
        gas = sum(n for k, n in part.still.items() if k.startswith('gas '))
        return max(gas, 0.0) * GASR * (warm + 273.15) / room

    # ---- what others see

    def _warn(self, part, kind, text):
        self.seen.setdefault((part.obj.name, kind), (self.sim.clock, text))

    def _colors(self, conc, ph):
        """The color that light keeps on its way through the water, with whatever floats in it."""
        nf, ns = self.nf, self.ns
        dark = np.concatenate((conc[:, :nf], conc[:, nf + ns:nf + ns + len(self.others)]), axis=1) @ self.takes
        for name in matter.INDICATORS:
            if name in self.at:
                rows = matter.INDICATORS[name]
                shade = np.stack([np.interp(ph, [r[0] for r in rows], [r[1][k] for r in rows]) for k in range(3)], 1)
                dark += np.minimum(conc[:, self.at[name], None] * 1e4, 3) * shade
        if 'Starch' in self.at and 'I2' in self.at:
            deep = np.minimum(np.minimum(conc[:, self.at['I2']] * 2e5, conc[:, self.at['Starch']] * 2e4), 1.0)
            dark += deep[:, None] * np.array((3.6, 3.2, 1.2))
        clear = np.array((0.55, 0.78, 0.92)) * np.exp(-np.minimum(dark, 8))
        if not ns:
            return clear
        grams = conc[:, nf:nf + ns] * self.grams
        weight = grams.sum(axis=1, keepdims=True)
        cloud = grams @ self.tint / np.maximum(weight, 1e-12)
        return clear + (cloud * np.exp(-np.minimum(dark, 8) * 0.4) - clear) * (1 - np.exp(-1.2 * weight))

    def conductivity(self, cell):
        """mS/cm in one cell."""
        return float(self.conducting([cell])[0])

    def conducting(self, cells):
        """mS/cm in some cells. Ions slow each other down, after Debye, Hueckel and Onsager with the size of the ions (Falkenhagen)."""
        rows, water = self.sim.conc[cells], self.water
        water.setup(rows[:, self.at['~C']])
        strong = self.strong[cells] if self.strong is not None and len(self.strong) == len(self.sim.conc) else None
        ph, c = water.solve(rows[:, :self.nf], rows[:, self.at['~pH']], strong)
        h, oh = water.plain(ph)
        kelvin, pair = np.clip(rows[:, self.at['~C']], 0, 100) + 273.15, water.pairs(c)
        alone = c - pair @ (water.to_plus + water.to_minus)
        thin = _viscosity(298.15) / _viscosity(kelvin)      # thinner when warm, so that ions move faster
        amount = np.concatenate((alone, pair, h[:, None], oh[:, None]), axis=1)
        z = np.abs(np.concatenate((water.z, water.zz, (1, 1))))
        single = np.concatenate((water.conduct, 40.0 * water.zz ** 2, (matter.CONDUCT['H+'], matter.CONDUCT['OH-'])))
        power = np.concatenate((np.full(len(single) - 2, 0.88), (0.62, 0.82)))      # fitted to CRC values at 0 to 100 C
        full = single * thin[:, None] ** power
        ionic = 0.5 * (amount @ z ** 2)
        mean = amount @ z ** 3 / np.maximum(amount @ z ** 2, 1e-30)
        root = np.sqrt(ionic)
        slow = (30.1 * thin[:, None] * z ** 2 + 0.229 * full * z * mean[:, None]) * (root / (1 + 1.4 * mean * root))[:, None]
        return (amount * np.maximum(full - slow, 0.1 * full)).sum(axis=1)

    def species(self, cell):
        """{ion or molecule: mol/L} in one cell, the pH and the temperature."""
        row = self.sim.conc[cell]
        self.water.setup(row[None, self.at['~C']])
        ph, c = self.water.solve(row[None, :self.nf], row[None, self.at['~pH']])
        h, oh = self.water.plain(ph)
        return {**dict(zip(self.water.labels, c[0].tolist())), 'H+': float(h[0]), 'OH-': float(oh[0])}, float(ph[0]), float(row[self.at['~C']])

    def report(self, parts):
        rows, parts = [], list(parts)
        told = {}
        if self.sim.conc is not None:
            cells = [p.nodes[0] for p in parts if p.role in {'TANK', 'SUPPLY'}]
            told = dict(zip(cells, self.conducting(cells).tolist())) if cells else {}
        for part in parts:
            row = dict.fromkeys((*KEYS, *DEEP), np.nan)
            if part.role in {'TANK', 'SUPPLY'} and self.sim.conc is not None:
                cell = part.nodes[0]
                c = self.sim.conc[cell]
                if part.role == 'SUPPLY' or part.volume > 5e-5:
                    row.update(ph=max(c[self.at['~pH']], 0), degrees=c[self.at['~C']], conduct=max(told[cell], 0))
                    cloud = float(c[self.nf:self.nf + self.ns] @ self.grams) if self.ns else 0.0
                    if cloud > 5e-4:
                        row['cloud'] = cloud
                if part.role == 'TANK':
                    heap = np.array([part.still.get(k, 0.0) for k in self.solids]) * self.grams if self.ns else np.zeros(0)
                    if heap.sum() > 5e-3:
                        dense = np.array([matter.DENSE.get(k, 2.6) if k in METALS else 0.25 * matter.DENSE.get(k, 2.6) for k in self.solids])
                        litres = float((heap / dense).sum()) / 1000     # flakes lie loose
                        row['settled'] = heap.sum()
                        row['settled_share'] = min(max(litres / 1000 / part.capacity, 0.0), 1.0)
                        row['solid_r'], row['solid_g'], row['solid_b'] = heap @ self.tint / heap.sum()
                    if self.sealed(part):
                        row['gas_psi'] = max((self.pressure(part) - ATM) / 6894.757, 0)
                    fizz = self.fizz.get(part.obj.name, 0.0)
                    if fizz > 1e-3:
                        row['fizz'] = fizz
                        row['fizzing'] = fizz / 60 / max(part.volume * 1000, 0.05)       # share of its volume each second
            rows.append([row[k] for k in (*KEYS, *DEEP)])
        return rows

    def alerts(self):
        return [f"{name}: {text}" for (name, _kind), (_clock, text) in sorted(self.seen.items(), key=lambda x: x[1][0])]


def _viscosity(kelvin):
    """Pa s of water, within 2.5% from 0 to 370 C (Likhachev and others use the same form)."""
    return 2.414e-5 * 10 ** (247.8 / (kelvin - 140))


def _glass(grams, celsius):
    """One tank of a litre with a mixture in it, that keeps its heat: (simulation, tank, reactor)."""
    flow = SimpleNamespace(contents=[SimpleNamespace(name=k, grams=g) for k, g in grams.items()], sources=(), celsius=celsius, sealed=False,
                           stirred=True, insulated=True, gas_psi=0.0)
    part = SimpleNamespace(obj=SimpleNamespace(name="Glass", flow_part=flow), role='TANK', nodes=[0], volume=0.001, capacity=0.0015, footprint=1e-5, still={})
    sim = SimpleNamespace(parts={'FLUID': {"Glass": part}}, conc=None, clock=0.0, notes=[], electrodes=())
    own = Reactor(sim, [part], ())
    sim.conc = own.starting(part)[None].copy()
    own.water.setup(sim.conc[:, own.at['~C']])
    return sim, part, own


def begins(grams, celsius=ROOM):
    """What a litre of water with these in it is at the first moment: ({family, solid or chemical: grams}, temperature, pH)."""
    sim, part, own = _glass(grams, celsius)
    row = sim.conc[0]
    held = {k: float(row[n] * own.mass[n]) for k, n in own.at.items() if k not in EXTRA and row[n] > 0}
    for k, n in part.still.items():
        if k in own.at:
            held[k] = held.get(k, 0.0) + n * own.mass[own.at[k]]
    return held, float(row[own.at['~C']]), float(row[own.at['~pH']])


def sample(grams, seconds=None, celsius=ROOM):
    """What a litre of a mixture turns into: {gram amounts of solids and litres of gases that form, pH, colors...}.

    grams: {chemical: grams in each litre}. It is kept from losing heat, and gas can leave. seconds: None waits as long as it needs, up to 30 days."""
    sim, part, own = _glass(grams, celsius)
    first = own._colors(sim.conc, sim.conc[:, own.at['~pH']])[0]
    solids = lambda: {k: float(sim.conc[0, own.at[k]] + part.still.get(k, 0.0)) * own.mass[own.at[k]] for k in own.solids}
    dissolved = sim.conc[0, :own.nf].copy()
    out = dict(before=tuple(first), ph_before=float(sim.conc[0, own.at['~pH']]), start=solids())
    if seconds is None:
        have = {'O2', 'N2'}.union(*(own._what(k) for k in grams))
        slow = [r['id'] for r in own.rules if r['id'] in nature.LATE]
        seconds = 30 * nature.DAY if any(set(l) | {k for k in o if k in LOOSE} <= own._reach(have) for i, l, _r, _k, _e, o, _m in matter.CLOCKED if i in slow) else 900.0
        part.obj.flow_part.insulated = seconds < nature.DAY
        part.footprint = 1e-5 if seconds < nature.DAY else 3e-3       # in days, air gets in
    warm, cold, step = celsius, celsius, 0.1
    while sim.clock < seconds:
        own.run(sim.conc, {"Glass": 0.001}, step)
        sim.clock += step
        now = float(sim.conc[0, own.at['~C']])
        warm, cold, step = max(warm, now), min(cold, now), min(step * 1.12, max(seconds / 60, 30.0))
    end, start = solids(), out.pop('start')
    row = sim.conc[0].copy()        # with what has settled stirred up again, for the color
    for k in own.solids:
        row[own.at[k]] = end[k] / own.mass[own.at[k]]
    ph = sim.conc[:, own.at['~pH']]
    volume = GASR * (now + 273.15) / ATM * 1000
    out.update(ph=float(ph[0]), celsius=now, warmest=warm, coldest=cold, after=tuple(own._colors(row[None], ph)[0]),
               gases={gas: n * volume for (_name, gas), n in own.vented.items() if n * volume > 0.005},
               solids={k: g - start[k] for k, g in end.items() if g - start[k] > 0.01}, gone={k: start[k] - g for k, g in end.items() if start[k] - g > 0.01},
               ran={k for k, n in own.ran.items() if n > 1e-6}, seconds=seconds, unknown=list(own.odd),
               water={k: float(sim.conc[0, own.at[k]] - dissolved[own.at[k]]) for k in own.families if k not in {'O2', 'N2', 'Carbonate'}})
    return out


def _plain_side(side):
    """One side of a typed reaction, in families and solids. Water is left out."""
    out = {}
    for name, n in side.items():
        known = matter.find(name)
        for k, m in (CHEMICALS[known][1] if known else {FAMILY_OF.get(name, name): 1}).items():
            if k != 'H2O':
                out[k] = out.get(k, 0) + n * m
    return out


# ---- electrodes

class Cell:
    """Two electrodes in one tank, or in two that a salt bridge joins. It takes current, or gives it."""

    def __init__(self, part, tanks):
        s = part.obj.flow_part
        self.part, self.tanks, self.kinds = part, tanks, (s.anode, s.cathode)
        self.area, self.gap = s.plate_cm2 * 1e-4, s.gap_cm * 1e-2
        self.amps = self.volts = 0.0
        self.forward, self.back, self.ohms = 1.23, 0.0, 1e6
        self.picks, self.runs, self.stamp = [None, None], None, None

    def _half(self, key, species, ph, celsius):
        """Volts of a half reaction in this water, against hydrogen."""
        less, more, n, volts, _extra = matter.HALVES[key]
        step = GASR * (celsius + 273.15) / FARADAY
        if key in {'H2', 'O2'}:
            return volts - step * LN10 * ph
        dissolved = 0.0
        for text, sign in ((less, 1), (more, -1)):
            num, _, name = text.rpartition('*')
            if name in FAMILIES:
                ion = FAMILIES[name][0][0]
                dissolved += sign * float(num or 1) * math.log(max(species.get(ion, 0.0), 1e-6))
        return volts + step / n * dissolved

    def look(self, reactor):
        """Find what each electrode would do, from the water as it is now."""
        ends, inner = [], 0.0
        for side, tank in enumerate(self.tanks):
            name, metal, more_h, more_o, _text = matter.ELECTRODES[self.kinds[side]]
            cell = tank.nodes[0]
            species, ph, warm = reactor.species(cell)
            takes, gives = [('H2', self._half('H2', species, ph, warm), more_h)], [('O2', self._half('O2', species, ph, warm), more_o)]
            for key, (less, more, _n, _v, extra) in matter.HALVES.items():
                if key in {'H2', 'O2'}:
                    continue
                volts = self._half(key, species, ph, warm)
                low = less.rpartition('*')[2]
                if low in FAMILIES and low in reactor.at and species.get(FAMILIES[low][0][0], 0) > 1e-4 and all(
                        k.rpartition('*')[2] in reactor.at for k in more.split()) and key not in {'Mg', 'Al'}:
                    takes.append((key, volts, extra))
                high = more.rpartition('*')[2]
                if key == metal or high in FAMILIES and high in reactor.at and species.get(high, 0) > 1e-4 and low in reactor.at and key in {'Cl2', 'I2', 'Fe3'}:
                    gives.append((key, volts, extra))
            ends.append((max(takes, key=lambda r: r[1] - r[2]), min(gives, key=lambda r: r[1] + r[2])))
            inner += self.gap / 2 / max(reactor.conductivity(cell) * 0.1, 5e-6) / self.area
        self.ohms = inner + 2e-4 / self.area
        a, b = ends
        # Current into the first electrode takes electrons away there and gives them at the second.
        self.runs = (a[1], b[0]), (a[0], b[1])
        self.forward = a[1][1] + a[1][2] - (b[0][1] - b[0][2])
        # While it gives power by itself, the extra volts stay small, because its current does.
        self.back = a[0][1] - 0.2 * a[0][2] - (b[1][1] + 0.2 * b[1][2])

    def judge(self, reactor):
        """Say why nothing happens, or what to look out for."""
        if self.runs is None or min(t.volume for t in self.tanks) < 5e-5:
            return
        if self.volts > 0.3 and abs(self.amps) < 1e-6 and self.volts < self.forward and self.forward > 0.3:
            reactor._warn(self.part, 'low', f"The reaction at its electrodes needs about {self.forward:.1f} V to start, and gets {self.volts:.1f} V")
        elif self.volts > self.forward + 0.2 and self.ohms > 5000:
            reactor._warn(self.part, 'pure', "Its liquid hardly conducts. Dissolve a salt, an acid or a base in it")
        if self.amps > 0.01 and self.runs[0][0][0] == 'Cl2':
            reactor._warn(self.part, 'chlorine', "Chlorine gas forms at the anode, which is toxic. For real, use sodium sulfate or soda instead of table salt")

    def make(self, reactor, side, row, litres, dt):
        """Change the water around one electrode by what the current did."""
        if abs(self.amps) < 1e-12 or self.runs is None:
            return
        run = self.runs[0 if self.amps > 0 else 1]
        electrons = abs(self.amps) * dt / FARADAY / litres
        taking = (side == 1) == (self.amps > 0)
        key = run[side][0]
        self.picks[side] = key, taking
        self._half_step(reactor, key, taking, electrons, row)
        apart = self.tanks[0] is not self.tanks[1]
        if apart:       # the salt bridge keeps both sides neutral
            row[reactor.at['K+' if taking else 'NO3-']] += electrons
        # The power that goes in ends up as heat, except for what the reaction keeps.
        row[reactor.at['~E']] += self.volts * self.amps * dt / 1000 / litres / 2

    def _half_step(self, reactor, key, taking, electrons, row):
        less, more, n, _v, _e = matter.HALVES[key]
        change = {}
        for text, sign in ((less, -1), (more, 1)):
            num, _, name = text.rpartition('*')
            if name:
                change[name] = change.get(name, 0) + sign * float(num or 1) * (1 if taking else -1)
        own = {matter.ELECTRODES[k][1] for k in self.kinds}
        x = electrons / n
        real = {k: v for k, v in change.items() if not (k in own and v < 0)}        # the electrode itself does not run out
        most = min((row[reactor.at[k]] / -v for k, v in real.items() if v < 0 and k in reactor.at), default=math.inf)
        if x > most:        # what is not there can't take part, so water does
            rest, x = x - most, most
            if key not in {'H2', 'O2'}:
                self._half_step(reactor, 'H2' if taking else 'O2', taking, rest * n, row)
        if key == 'O2':     # as a source of oxygen, or taking it up
            change = {'O2': -1.0 if taking else 1.0}
        for k, v in real.items() if key != 'O2' else change.items():
            if k in reactor.at:
                row[reactor.at[k]] += v * x
        row[reactor.at['~E']] -= x * (sum(v * formation(k) for k, v in change.items()) + (2 if taking else -2) * matter.WATER[0] * (key == 'O2'))
