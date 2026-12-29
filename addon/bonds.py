# SPDX-License-Identifier: GPL-3.0-or-later
"""What the outer electrons of each element make it do, and what it bonds with most strongly. No bpy.

BONDS holds the energy that it takes to pull two atoms apart, D at 25 C in kJ for a mole of them, both alone as a gas. From Y.-R. Luo,
"Bond Dissociation Energies", CRC Handbook of Chemistry and Physics (values of 2009), rounded. Values that are only known as an upper
limit are left out where they would change the order. Cl-Cl there repeats the line of Cl-D, so it is taken from the enthalpy of the
free atom in the same tables. Hg-O is left out, because later work found it to be far weaker.
STATES holds the energy to take the first electron away, kJ/mol (NIST), and the common oxidation states, both from mendeleev 1.4.0 (MIT).
"""
from . import elements

BONDS = {
    'H': {'H': 436, 'C': 338, 'O': 430, 'F': 570, 'S': 354, 'Cl': 431}, 'C': {'C': 618, 'N': 750, 'O': 1076, 'F': 514, 'S': 713, 'Cl': 395},
    'N': {'N': 945, 'O': 632, 'S': 467, 'Cl': 334}, 'O': {'O': 498, 'F': 220, 'S': 518, 'Cl': 267}, 'F': {'F': 159, 'S': 344, 'Cl': 261},
    'S': {'S': 425, 'Cl': 242}, 'Cl': {'Cl': 243}, 'Br': {'H': 366, 'C': 318, 'N': 281, 'O': 238, 'F': 280, 'S': 218, 'Cl': 219, 'Br': 194},
    'I': {'H': 298, 'C': 253, 'N': 159, 'O': 233, 'Cl': 211, 'I': 152}, 'Li': {'H': 238, 'O': 341, 'F': 577, 'S': 313, 'Cl': 469, 'Li': 105},
    'Be': {'H': 221, 'O': 437, 'F': 573, 'S': 372, 'Cl': 434, 'Be': 59},
    'B': {'H': 345, 'C': 448, 'N': 378, 'O': 809, 'F': 732, 'S': 577, 'Cl': 427, 'B': 290}, 'Na': {'H': 186, 'O': 270, 'F': 477, 'Cl': 412, 'Na': 75},
    'Mg': {'H': 127, 'O': 358, 'F': 463, 'S': 234, 'Cl': 312, 'Mg': 11}, 'Al': {'H': 288, 'C': 268, 'O': 502, 'F': 675, 'S': 332, 'Cl': 502, 'Al': 264},
    'Si': {'H': 293, 'C': 447, 'N': 437, 'O': 800, 'F': 576, 'S': 617, 'Cl': 417, 'Si': 310},
    'P': {'H': 297, 'C': 508, 'N': 617, 'O': 589, 'S': 442, 'P': 489}, 'K': {'H': 175, 'O': 272, 'F': 489, 'Cl': 433, 'K': 57},
    'Ca': {'H': 224, 'O': 383, 'F': 529, 'S': 335, 'Cl': 409, 'Ca': 17},
    'Sc': {'H': 205, 'C': 444, 'N': 464, 'O': 671, 'F': 599, 'S': 478, 'Cl': 331, 'Sc': 163},
    'Ti': {'H': 205, 'C': 423, 'N': 476, 'O': 667, 'F': 569, 'S': 418, 'Cl': 405, 'Ti': 118},
    'V': {'H': 209, 'C': 423, 'N': 523, 'O': 637, 'F': 590, 'S': 449, 'Cl': 477, 'V': 269},
    'Cr': {'H': 190, 'N': 378, 'O': 461, 'F': 523, 'S': 331, 'Cl': 380, 'Cr': 152}, 'Mn': {'H': 251, 'O': 362, 'F': 445, 'S': 301, 'Cl': 338, 'Mn': 62},
    'Fe': {'H': 148, 'C': 376, 'O': 407, 'F': 447, 'S': 329, 'Cl': 336, 'Fe': 118}, 'Co': {'H': 245, 'O': 397, 'F': 431, 'S': 331, 'Cl': 344},
    'Ni': {'H': 240, 'C': 337, 'O': 366, 'F': 440, 'S': 356, 'Cl': 372, 'Ni': 204}, 'Cu': {'H': 255, 'O': 287, 'F': 414, 'S': 275, 'Cl': 378, 'Cu': 201},
    'Zn': {'H': 86, 'F': 364, 'S': 225, 'Cl': 229, 'Zn': 22}, 'Ga': {'H': 266, 'O': 374, 'F': 584, 'Cl': 463},
    'Ge': {'H': 263, 'C': 456, 'O': 658, 'F': 523, 'S': 534, 'Cl': 391, 'Ge': 264},
    'As': {'H': 274, 'N': 489, 'O': 484, 'F': 410, 'S': 380, 'Cl': 448, 'As': 386},
    'Se': {'H': 313, 'C': 590, 'O': 430, 'F': 339, 'S': 371, 'Cl': 322, 'Se': 331}, 'Rb': {'H': 173, 'O': 276, 'F': 494, 'Cl': 428, 'Rb': 49},
    'Sr': {'H': 164, 'O': 426, 'F': 538, 'S': 339, 'Cl': 409, 'Sr': 17}, 'Y': {'C': 418, 'N': 477, 'O': 714, 'F': 685, 'S': 528, 'Cl': 523, 'Y': 270},
    'Zr': {'C': 496, 'N': 565, 'O': 766, 'F': 627, 'S': 572, 'Cl': 530, 'Zr': 298}, 'Nb': {'C': 524, 'O': 727, 'Nb': 513},
    'Mo': {'H': 203, 'C': 482, 'O': 502, 'F': 464, 'Mo': 436}, 'Tc': {'C': 564, 'O': 548, 'Tc': 330},
    'Ru': {'H': 223, 'C': 648, 'O': 528, 'F': 402, 'Ru': 193}, 'Rh': {'H': 241, 'C': 580, 'O': 405, 'Rh': 236}, 'Pd': {'H': 234, 'C': 436, 'O': 238},
    'Ag': {'H': 202, 'O': 221, 'F': 357, 'S': 217, 'Cl': 279, 'Ag': 163}, 'Cd': {'H': 69, 'O': 236, 'F': 305, 'S': 209, 'Cl': 208, 'Cd': 7},
    'In': {'H': 243, 'O': 346, 'F': 516, 'S': 288, 'Cl': 436, 'In': 82}, 'Sn': {'H': 264, 'O': 528, 'F': 476, 'S': 467, 'Cl': 350, 'Sn': 187},
    'Sb': {'H': 240, 'N': 460, 'O': 434, 'F': 439, 'S': 379, 'Cl': 360, 'Sb': 302}, 'Te': {'H': 271, 'O': 377, 'S': 335, 'Te': 258},
    'Cs': {'H': 175, 'O': 293, 'F': 517, 'Cl': 446, 'Cs': 44}, 'Ba': {'H': 192, 'O': 562, 'F': 581, 'S': 418, 'Cl': 443},
    'La': {'C': 463, 'N': 519, 'O': 798, 'F': 659, 'S': 573, 'Cl': 522, 'La': 245},
    'Ce': {'C': 443, 'N': 519, 'O': 790, 'F': 582, 'S': 569, 'Cl': 457, 'Ce': 252}, 'Pr': {'O': 740, 'F': 582, 'S': 493, 'Cl': 424, 'Pr': 129},
    'Nd': {'O': 703, 'F': 545, 'S': 472, 'Cl': 419, 'Nd': 83}, 'Sm': {'O': 573, 'F': 565, 'S': 389, 'Cl': 419, 'Sm': 54},
    'Eu': {'O': 473, 'F': 544, 'S': 366, 'Cl': 406, 'Eu': 45}, 'Gd': {'O': 715, 'F': 590, 'S': 527, 'Cl': 451, 'Gd': 206},
    'Tb': {'O': 694, 'F': 561, 'S': 515, 'Cl': 470, 'Tb': 139}, 'Dy': {'O': 615, 'F': 531, 'S': 414, 'Cl': 392, 'Dy': 70},
    'Ho': {'O': 606, 'F': 540, 'S': 428, 'Cl': 409, 'Ho': 70}, 'Er': {'O': 606, 'F': 565, 'S': 418, 'Cl': 449, 'Er': 75},
    'Tm': {'O': 514, 'F': 510, 'S': 368, 'Cl': 378, 'Tm': 54}, 'Yb': {'H': 183, 'O': 388, 'F': 518, 'S': 167, 'Cl': 375, 'Yb': 16},
    'Lu': {'O': 669, 'F': 405, 'S': 508, 'Cl': 326, 'Lu': 142}, 'Hf': {'C': 540, 'N': 535, 'O': 801, 'F': 650, 'Hf': 328},
    'Ta': {'N': 607, 'O': 839, 'F': 573, 'S': 670, 'Cl': 544, 'Ta': 390}, 'W': {'O': 720, 'F': 544, 'Cl': 419, 'W': 666}, 'Re': {'O': 627, 'Re': 432},
    'Os': {'C': 608, 'O': 575, 'Os': 415}, 'Ir': {'C': 631, 'O': 414, 'Ir': 361}, 'Pt': {'H': 330, 'C': 578, 'N': 374, 'O': 419, 'Pt': 307},
    'Au': {'H': 301, 'O': 223, 'F': 294, 'S': 254, 'Cl': 280, 'Au': 226}, 'Hg': {'H': 40, 'F': 180, 'S': 217, 'Cl': 92, 'Hg': 8},
    'Tl': {'H': 195, 'O': 213, 'F': 439, 'Cl': 373, 'Tl': 59}, 'Pb': {'H': 157, 'O': 382, 'F': 355, 'S': 398, 'Cl': 301, 'Pb': 87},
    'Bi': {'H': 283, 'O': 337, 'F': 367, 'S': 316, 'Cl': 300, 'Bi': 204}, 'Po': {'Po': 187}, 'Ra': {'Cl': 343}, 'Ac': {'O': 794},
    'Th': {'C': 453, 'N': 577, 'O': 877, 'F': 652, 'Cl': 489, 'Th': 289}, 'Pa': {'O': 792},
    'U': {'C': 455, 'N': 531, 'O': 755, 'F': 648, 'S': 528, 'Cl': 439, 'U': 222}, 'Np': {'O': 731}, 'Pu': {'N': 469, 'O': 656, 'F': 538}, 'Am': {'O': 553},
    'Cm': {'O': 710}, 'Bk': {'O': 598}, 'Cf': {'O': 498}, 'Es': {'O': 460}, 'Fm': {'O': 443}, 'Md': {'O': 418}, 'No': {'O': 268}, 'Lr': {'O': 665},
    'He': {'He': 4}, 'Ne': {'Ne': 4}, 'Ar': {'Ar': 5}, 'Kr': {'O': 8, 'F': 7, 'Kr': 5}, 'Xe': {'N': 27, 'O': 36, 'F': 14, 'Cl': 7, 'Xe': 6},
}

STATES = {
    'H': (1312, (-1, 1)), 'He': (2372, ()), 'Li': (520, (1,)), 'Be': (900, (2,)), 'B': (801, (3,)), 'C': (1086, (-4, 4)), 'N': (1402, (-3, 3, 5)),
    'O': (1314, (-2,)), 'F': (1681, (-1,)), 'Ne': (2081, ()), 'Na': (496, (1,)), 'Mg': (738, (2,)), 'Al': (578, (3,)), 'Si': (787, (-4, 4)),
    'P': (1012, (-3, 3, 5)), 'S': (1000, (-2, 2, 4, 6)), 'Cl': (1251, (-1, 1, 3, 5, 7)), 'Ar': (1521, ()), 'K': (419, (1,)), 'Ca': (590, (2,)),
    'Sc': (633, (3,)), 'Ti': (659, (4,)), 'V': (651, (5,)), 'Cr': (653, (3, 6)), 'Mn': (717, (2, 4, 7)), 'Fe': (762, (2, 3)), 'Co': (760, (2, 3)),
    'Ni': (737, (2,)), 'Cu': (745, (2,)), 'Zn': (906, (2,)), 'Ga': (579, (3,)), 'Ge': (762, (-4, 2, 4)), 'As': (944, (-3, 3, 5)), 'Se': (941, (-2, 2, 4, 6)),
    'Br': (1140, (-1, 1, 3, 5)), 'Kr': (1351, (2,)), 'Rb': (403, (1,)), 'Sr': (549, (2,)), 'Y': (600, (3,)), 'Zr': (640, (4,)), 'Nb': (652, (5,)),
    'Mo': (684, (4, 6)), 'Tc': (687, (4, 7)), 'Ru': (710, (3, 4)), 'Rh': (720, (3,)), 'Pd': (804, (2, 4)), 'Ag': (731, (1,)), 'Cd': (868, (2,)),
    'In': (558, (3,)), 'Sn': (709, (-4, 2, 4)), 'Sb': (831, (-3, 3, 5)), 'Te': (869, (-2, 2, 4, 6)), 'I': (1008, (-1, 1, 3, 5, 7)), 'Xe': (1170, (2, 4, 6)),
    'Cs': (376, (1,)), 'Ba': (503, (2,)), 'La': (538, (3,)), 'Ce': (534, (3, 4)), 'Pr': (528, (3,)), 'Nd': (533, (3,)), 'Pm': (539, (3,)), 'Sm': (545, (3,)),
    'Eu': (547, (2, 3)), 'Gd': (593, (3,)), 'Tb': (566, (3,)), 'Dy': (573, (3,)), 'Ho': (581, (3,)), 'Er': (589, (3,)), 'Tm': (597, (3,)), 'Yb': (603, (3,)),
    'Lu': (524, (3,)), 'Hf': (659, (4,)), 'Ta': (728, (5,)), 'W': (759, (4, 6)), 'Re': (756, (4,)), 'Os': (814, (4,)), 'Ir': (865, (3, 4)),
    'Pt': (864, (2, 4)), 'Au': (890, (3,)), 'Hg': (1007, (1, 2)), 'Tl': (589, (1, 3)), 'Pb': (716, (2, 4)), 'Bi': (703, (3,)), 'Po': (812, (-2, 2, 4)),
    'At': (899, (-1, 1)), 'Rn': (1037, ()), 'Fr': (393, (1,)), 'Ra': (509, (2,)), 'Ac': (519, (3,)), 'Th': (609, (4,)), 'Pa': (568, (5,)), 'U': (598, (6,)),
    'Np': (605, (5,)), 'Pu': (581, (4,)), 'Am': (576, (3,)), 'Cm': (578, (3,)), 'Bk': (598, (3,)), 'Cf': (606, (3,)), 'Es': (614, (3,)), 'Fm': (627, (3,)),
    'Md': (635, (3,)), 'No': (639, (3,)), 'Lr': (479, (3,)), 'Rf': (581, (4,)), 'Db': (656, ()), 'Sg': (753, ()), 'Bh': (743, ()), 'Hs': (733, ()),
}

METALS = {'ALKALI', 'EARTH', 'TRANSITION', 'METAL', 'LANTHANIDE', 'ACTINIDE'}
COMMON = "H C N O F Na Mg Al Si P S Cl K Ca Ti Mn Fe Cu Zn Ag I Pb".split()      # what a long list is shortened to
WORDS = "no one two three four five six seven eight".split()
UP, LOW = str.maketrans('0123456789+-', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻'), str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')
_made = {}


def metal(e):
    return e.kind in METALS


def outer(e):
    """How many electrons are in the outer ring."""
    return e.shells[-1]


def places(e):
    """How many the outer ring has room for before it counts as full."""
    return 2 if e.number <= 2 else 8


def main(e):
    """Whether only the outer ring matters, as in the tall columns of the table."""
    return e.kind not in {'TRANSITION', 'LANTHANIDE', 'ACTINIDE'} and e.number <= 88


def missing(e):
    return places(e) - outer(e)


def table():
    """{symbol: {partner: kJ/mol}}, both ways."""
    if 'table' not in _made:
        rows = {}
        for a, row in BONDS.items():
            for b, energy in row.items():
                rows.setdefault(a, {})[b] = energy
                rows.setdefault(b, {})[a] = energy
        _made['table'] = rows
    return _made['table']


def partners(symbol, most=6):
    """[(symbol, kJ/mol)] of what an element holds on to most strongly, the strongest first. Rare ones only where they are asked for."""
    rows = table().get(symbol, {})
    kept = {b: v for b, v in rows.items() if b in COMMON or b == symbol}
    best = sorted(kept.items(), key=lambda r: (-r[1], elements.FIND[r[0]].number))[:most]
    if symbol in rows and symbol not in {b for b, _v in best} and best:      # its own kind is always worth comparing
        best[-1] = symbol, rows[symbol]
    if 'H' in rows and len(best) == most and 'H' not in {b for b, _v in best}:              # and hydrogen, as in water
        at = next(k for k in range(most - 1, -1, -1) if best[k][0] != symbol)
        best[at] = 'H', rows['H']
        best.sort(key=lambda r: -r[1])
    return best


def kind(a, b):
    """'ION' if one takes electrons from the other, 'SHARE', 'HALF' in between, 'METAL', or 'NONE'."""
    if 'NOBLE' in (a.kind, b.kind):
        return 'NONE'
    if metal(a) and metal(b):
        return 'METAL'
    if a.pull is None or b.pull is None:
        return 'ION' if metal(a) or metal(b) else 'SHARE'
    if metal(a) or metal(b):
        return 'ION' if abs(a.pull - b.pull) >= 1.7 else 'HALF'
    return 'SHARE'


KINDS = {'ION': "Gives and takes", 'HALF': "Between giving and sharing", 'SHARE': "Shares", 'METAL': "Metal bond", 'NONE': "Hardly any bond"}


def needs(e):
    """How many electrons an atom gives, takes or shares in the usual case."""
    if metal(e):
        return outer(e) if main(e) and e.column <= 13 else min((s for s in STATES.get(e.symbol, (0, ()))[1] if s > 0), default=outer(e))
    return min(missing(e), outer(e)) if e.kind != 'NOBLE' else 0


def formula(a, b):
    """What the two usually make, such as CaCl2, for simple cases. An empty text for all others."""
    if a.symbol == b.symbol:
        return f"{a.symbol}₂" if a.symbol in {'H', 'N', 'O', 'F', 'Cl', 'Br', 'I'} else ""
    if metal(b) and not metal(a) or not metal(a) and (a.pull or 0) > (b.pull or 0):
        a, b = b, a             # the one that pulls less is written first
    if a.symbol == 'H' and b.symbol in {'C', 'N'}:
        a, b = b, a
    x, y = 3 if a.symbol == 'B' else needs(a), needs(b)
    if metal(a):
        if not main(a) or a.symbol == 'Be' or a.column > 13 or a.symbol == 'Tl' or b.symbol not in {'F', 'Cl', 'Br', 'I', 'O', 'S'}:
            return ""
    elif not (b.symbol == 'H' and a.symbol in {'B', 'C', 'Si', 'Ge', 'N', 'P', 'As'} or a.symbol == 'H' and b.symbol in {'O', 'S', 'F', 'Cl', 'Br', 'I'}
              or b.symbol in {'F', 'Cl'} and a.symbol in {'B', 'C', 'Si', 'Ge', 'N', 'P', 'As'} or a.symbol + b.symbol in {'CO', 'SiO', 'GeO', 'CS', 'BO'}):
        return ""
    small = next(k for k in range(min(x, y), 0, -1) if x % k == 0 and y % k == 0)
    n, m = y // small, x // small
    return a.symbol + (str(n).translate(LOW) if n > 1 else "") + b.symbol + (str(m).translate(LOW) if m > 1 else "")


def ion(e, charge):
    size = abs(charge)
    return e.symbol + ((str(size) if size > 1 else "") + ("+" if charge > 0 else "-")).translate(UP)


def _many(n, what="electron"):
    return f"{WORDS[n] if n < len(WORDS) else n} {what}{'' if n == 1 else 's'}"


def _list(rows):
    rows = [WORDS[r] if isinstance(r, int) else r for r in rows]
    return rows[0] if len(rows) == 1 else ", ".join(rows[:-1]) + " or " + rows[-1]


def ring(e):
    """What the outer ring looks like, in one sentence."""
    if e.kind == 'NOBLE':
        return f"Its outer ring is full: {outer(e)} of {places(e)} places are taken."
    if e.symbol == 'Pd':
        return "It is the odd one out: its outer ring is empty, and the full ring of 18 below it forms its outside."
    if e.column == 12:
        return "Its outer ring holds two electrons. The ring below is complete, so only these two take part."
    if main(e):
        left = missing(e)
        return f"Its outer ring holds {_many(outer(e))}. There is room for {places(e)}, so {WORDS[left]} {'is' if left == 1 else 'are'} missing."
    return f"Its outer ring holds {_many(outer(e))}, and electrons from the rings below it join in."


def why(e):
    """What it does because of that, in a few plain sentences."""
    hold, states = STATES.get(e.symbol, (None, ()))
    s = e.symbol
    plus = [x for x in states if x > 0]
    if e.number >= 104 or e.kind == 'ACTINIDE' and not table().get(s):
        return "Only a few atoms of it were ever made, and they decay fast. How it bonds is mostly known from calculations."
    if s in {'Kr', 'Xe'}:
        return "With nothing to gain, it is almost inert. Only the strongest takers, fluorine and oxygen, can use its outer electrons, because they sit far from the middle."
    if e.kind == 'NOBLE':
        return "With nothing to gain and nothing it would give, it stays alone. Two of its atoms barely stick to each other."
    if s == 'H':
        return "One more electron would fill its ring. It shares its one with nearly everything, or loses it and is then H⁺, the thing that makes acids sour."
    if e.kind == 'ALKALI':
        return f"Giving that one away is far easier than finding seven more. What is left is {ion(e, 1)}, with the full ring below as its new outside. That is why it reacts so fiercely."
    if s == 'Be':
        return "It is so small that it holds its two electrons tightly for a metal, so it shares them more than it gives them away."
    if e.kind == 'EARTH':
        return f"It gives both away and is left as {ion(e, 2)}, with the full ring below as its new outside. Twice the charge pulls harder on a partner than that of an alkali metal does."
    if e.kind == 'HALOGEN':
        return f"One more electron makes the ring full, so it pulls one from almost anything and becomes {ion(e, -1)}. With other nonmetals it shares a pair instead."
    if s in {'O', 'S', 'Se'}:
        return f"Two more make the ring full. It takes them from metals and becomes {ion(e, -2)}, or shares two pairs with other nonmetals, as in {'water' if s == 'O' else 'hydrogen ' + ('sulfide' if s == 'S' else 'selenide')}."
    if s in {'N', 'P', 'As'}:
        return "Three more make the ring full, and it mostly gets them by sharing three pairs. " + ("Two nitrogen atoms share three with each other, one of the strongest bonds there is, so the air hardly reacts." if s == 'N' else
                                                                                               "It is large enough to use all five in bonds as well, as in phosphate." if s == 'P' else "It is large enough to use all five in bonds as well.")
    if s in {'C', 'Si', 'Ge'}:
        return "Half full: too many to give, too many to find. So it shares all four, and makes four bonds. " + ("Carbon does this with other carbon atoms in chains and rings, and all life is built on that." if s == 'C' else
                                                                                                         "In sand each one holds four oxygen atoms." if s == 'Si' else "In a crystal each atom holds four others, as in silicon.")
    if s == 'B':
        return "It shares its three. That leaves its ring two short, so it still looks for a partner that brings a whole pair."
    if e.kind in {'LANTHANIDE', 'ACTINIDE'}:
        return f"It mostly uses {_list(plus)} of them in bonds." + (" The others sit deep inside and hardly notice partners, so the elements of this row behave almost alike." if e.kind == 'LANTHANIDE' else "")
    if e.kind == 'TRANSITION' and plus:
        return (f"So it can lend a different number to different partners. Mostly it is {_list(plus)}" if len(plus) > 1 else f"In most of its bonds it uses {_list(plus)} of them" if e.column != 12 else "It gives both") + (", as in " + " or ".join(ion(e, x) for x in plus if x <= 3 and (s, x) != ('Hg', 1)) if any(x <= 3 for x in plus) else "") + \
            "." + (" It holds them tightly for a metal, so it is slow to react." if hold and hold > 860 and s != 'Zn' and s != 'Cd' and s != 'Hg' else "")
    if metal(e) and plus:
        return f"As a metal it gives rather than takes, mostly {_list(plus)} of them." + (" The first two of its ring sit deeper and often stay behind." if len(plus) > 1 or s == 'Bi' else "")
    if states:
        return f"It stands between metals and nonmetals: it shares its electrons, and uses {_list(plus)} of them."
    return "How it bonds is hardly known, because all of it decays."


def reason(a, b):
    """Why these two hold on to each other as they do. a is the element that the page is about."""
    how = kind(a, b)
    energy = table().get(a.symbol, {}).get(b.symbol)
    if how == 'NONE':
        return "The rings are full, so nothing is given or shared. Only a faint pull between the atoms is left."
    if how == 'METAL':
        return "Both hold their outer electrons loosely. They drift around all atoms together, which holds a metal together and lets it conduct."
    if how in {'ION', 'HALF'}:
        giver, taker = (a, b) if metal(a) else (b, a)
        if how == 'HALF':
            return f"{taker.name} pulls harder on the electrons, but not hard enough to take them for good. The pair sits closer to {taker.name.lower()}."
        text = f"{taker.name} pulls much harder than {giver.name.lower()} does, so electrons move over. Then plus and minus attract each other"
        return text + (", and few pull like fluorine." if taker.symbol == 'F' else ", and two charges pull more than one." if taker.symbol in {'O', 'S'} else ".")
    if a.symbol == b.symbol == 'N' or {a.symbol, b.symbol} in ({'C', 'O'}, {'C', 'N'}, {'N', 'P'}):
        return "Alone together they share three pairs. Small atoms get close to each other, and three pairs between them hold very tightly."
    if a.symbol == b.symbol:
        n = min(missing(a), 4)
        if a.symbol == 'F':
            return "They share one pair, but both are small and crowded with electrons, which push each other apart. So the bond is weak, and fluorine reacts with almost anything."
        return f"Both miss the same, so they share evenly{': one pair' if n == 1 else ''}." + (" The larger the atoms, the weaker that is." if a.row > 2 else "")
    strong, other = (a, b) if (a.pull or 0) >= (b.pull or 0) else (b, a)
    apart = (strong.pull or 0) - (other.pull or 0)
    if apart < 0.5:
        return "Both pull about equally hard, so they share evenly."
    return f"They share, but {strong.name.lower()} pulls harder, so the electrons sit closer to it. That uneven pull makes the bond stronger" + (", and with hydrogen it is the start of an acid." if {a.symbol, b.symbol} in ({'H', 'F'}, {'H', 'Cl'}, {'H', 'Br'}, {'H', 'I'}) else ".") \
        if energy is None or energy > 300 else f"They share, but {strong.name.lower()} pulls harder. The bond is weak, because both would rather take electrons than lend them."
