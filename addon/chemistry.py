# SPDX-License-Identifier: GPL-3.0-or-later
"""Chemical formulas, reaction equations and reaction steps. No bpy."""
import re

import numpy as np

ATOMS = dict(H=1.008, He=4.0026, Li=6.94, Be=9.0122, B=10.81, C=12.011, N=14.007, O=15.999,
             F=18.998, Ne=20.180, Na=22.990, Mg=24.305, Al=26.982, Si=28.085, P=30.974,
             S=32.06, Cl=35.45, Ar=39.95, K=39.098, Ca=40.078, Ti=47.867, V=50.942, Cr=51.996,
             Mn=54.938, Fe=55.845, Co=58.933, Ni=58.693, Cu=63.546, Zn=65.38, Br=79.904,
             Sr=87.62, Ag=107.87, Sn=118.71, I=126.90, Ba=137.33, Pt=195.08, Au=196.97,
             Pb=207.2)
SOLVENT = 'H2O'         # water is the carrier, so water made or used is not tracked
UNKNOWN_MASS = 100.0    # g/mol for names that are not formulas, such as "Dye"

# (equation, rate, instant). Rates are illustrative, in mol/L and seconds.
STARTERS = (
    ("HCl + NaOH -> NaCl + H2O", 1.0, True),
    ("NaHCO3 + HCl -> NaCl + H2O + CO2", 1.0, True),
    ("CaCl2 + Na2CO3 -> CaCO3 + 2 NaCl", 5.0, False),
    ("H2O2 -> H2O + 0.5 O2", 0.001, False),
)
COLORS = {
    'HCl': (0.95, 0.15, 0.12), 'NaOH': (0.45, 0.15, 0.95), 'NaCl': (0.95, 0.85, 0.35),
    'NaHCO3': (0.2, 0.75, 0.65), 'CO2': (0.7, 0.7, 0.7), 'CaCl2': (0.1, 0.7, 0.25),
    'Na2CO3': (0.95, 0.4, 0.7), 'CaCO3': (0.9, 0.9, 0.85), 'H2O2': (0.2, 0.55, 1.0),
    'O2': (0.6, 0.85, 1.0),
}


def atoms(formula):
    """Atom counts of a formula such as Ca(OH)2, or None if it is not one."""
    stack = [{}]
    pos = 0
    pattern = re.compile(r'([A-Z][a-z]?)(\d*)|(\()|(\))(\d*)')
    while pos < len(formula):
        m = pattern.match(formula, pos)
        if not m:
            return None
        pos = m.end()
        if m.group(1):
            if m.group(1) not in ATOMS:
                return None
            stack[-1][m.group(1)] = stack[-1].get(m.group(1), 0) + int(m.group(2) or 1)
        elif m.group(3):
            stack.append({})
        else:
            if len(stack) < 2:
                return None
            inner = stack.pop()
            for key, num in inner.items():
                stack[-1][key] = stack[-1].get(key, 0) + num * int(m.group(5) or 1)
    return stack[0] if len(stack) == 1 and stack[0] else None


def molar_mass(name):
    found = atoms(name)
    return sum(ATOMS[k] * v for k, v in found.items()) if found else UNKNOWN_MASS


def _side(text):
    out = {}
    for term in text.split('+'):
        term = term.strip()
        if not term:
            continue
        m = re.fullmatch(r'(\d*\.?\d+)?\s*([A-Za-z(][\w()]*)', term)
        if not m:
            raise ValueError(f'Cannot read "{term}"')
        amount = float(m.group(1) or 1)
        if amount <= 0:
            raise ValueError(f'The amount in "{term}" must be above 0')
        out[m.group(2)] = out.get(m.group(2), 0) + amount
    return out


def parse(equation, water=False):
    """Return (reactants, products, note). Raises ValueError when unreadable."""
    parts = re.split(r'->|=>|=', equation)
    if len(parts) != 2:
        raise ValueError(f'Write "{equation}" as A + B -> C')
    left, right = _side(parts[0]), _side(parts[1])
    if not water and not [k for k in left if k != SOLVENT]:
        raise ValueError(f'"{equation}" needs something on the left')
    note = ""
    counted = [(sign * num, atoms(name)) for side, sign in ((left, 1), (right, -1))
               for name, num in side.items()]
    if right and all(c[1] for c in counted):
        total = {}
        for num, found in counted:
            for key, count in found.items():
                total[key] = total.get(key, 0) + num * count
        off = [k for k, v in total.items() if abs(v) > 1e-6]
        if off:
            note = f'"{equation}" is not balanced for {", ".join(off)}'
    return left, right, note


class Mix:
    """The chemicals and reactions of one run. Amounts are in mol/L."""

    def __init__(self, names, reactions):
        """reactions: (left, right, rate, instant) with dicts from parse()."""
        self.names = [n for n in names if n != SOLVENT]
        for left, right, _k, _i in reactions:
            for name in (*left, *right):
                if name not in self.names and name != SOLVENT:
                    self.names.append(name)
        self.mass = np.array([molar_mass(n) for n in self.names])
        self.rules = []
        for left, right, rate, instant in reactions:
            use, make = np.zeros((2, len(self.names)))
            for side, row in ((left, use), (right, make)):
                for name, num in side.items():
                    if name != SOLVENT:
                        row[self.names.index(name)] += num
            self.rules.append((use, make, 1e12 if instant else rate))

    def react(self, conc, dt):
        """Advance every cell. The speed is rate times each reactant to its amount."""
        for use, make, rate in self.rules:
            idx = np.nonzero(use)[0]
            most = (conc[:, idx] / use[idx]).min(axis=1)
            live = most > 1e-15
            if not live.any():
                continue
            c = conc[live][:, idx]
            lo, hi = np.zeros(len(c)), most[live].copy()
            # Implicit step, solved by halving. It never overshoots a reactant.
            for _ in range(45):
                x = (lo + hi) / 2
                left = np.maximum(c - x[:, None] * use[idx], 0)
                more = dt * rate * np.prod(left ** use[idx], axis=1) > x
                lo, hi = np.where(more, x, lo), np.where(more, hi, x)
            conc[live] += ((lo + hi) / 2)[:, None] * (make - use)
        return np.maximum(conc, 0)
