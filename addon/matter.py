# SPDX-License-Identifier: GPL-3.0-or-later
"""The library of chemistry: what there is, how it behaves in water, and which reactions are known. No bpy.

Sources: [W] WATEQ4F database of the USGS (logs of equilibrium constants and their enthalpies), [C] CRC Handbook tables of
formation enthalpies and ion conductivities, [S] Sander's compilation of Henry's law constants, [V] standard electrode
potentials as in the CRC Handbook, [E] estimate by Claude, only good for the right idea.
Amounts count in mol/L, energies in kJ/mol, at 25 C and 1 atm.
"""
from . import chemistry, nature

KJ = 4.184      # in one kcal, which is what [W] counts in

# Every substance in water is a family that trades H+ (and water) within itself at once, and all families are counted whole.
# (formula, charge, H+ given off since the first one, log K of that, its enthalpy), [W]. The first has the most H+.
FAMILIES = {
    'Na+': [('Na+', 1, 0, 0, 0)], 'K+': [('K+', 1, 0, 0, 0)],
    'Ca2+': [('Ca2+', 2, 0, 0, 0), ('CaOH+', 1, 1, -12.78, 64.0)], 'Mg2+': [('Mg2+', 2, 0, 0, 0), ('MgOH+', 1, 1, -11.44, 15.952 * KJ)],
    'Ba2+': [('Ba2+', 2, 0, 0, 0), ('BaOH+', 1, 1, -13.47, 60.0)], 'Mn2+': [('Mn2+', 2, 0, 0, 0), ('MnOH+', 1, 1, -10.59, 14.4 * KJ)], 'Ag+': [('Ag+', 1, 0, 0, 0)],
    'Fe2+': [('Fe2+', 2, 0, 0, 0), ('FeOH+', 1, 1, -9.5, 13.2 * KJ)],
    'Fe3+': [('Fe3+', 3, 0, 0, 0), ('FeOH2+', 2, 1, -2.19, 10.4 * KJ), ('Fe(OH)2+', 1, 2, -5.67, 17.1 * KJ),
             ('Fe(OH)3', 0, 3, -12.56, 24.8 * KJ), ('Fe(OH)4-', -1, 4, -21.6, 31.9 * KJ)],
    'Al3+': [('Al3+', 3, 0, 0, 0), ('AlOH2+', 2, 1, -5.0, 11.49 * KJ), ('Al(OH)2+', 1, 2, -10.1, 26.9 * KJ),
             ('Al(OH)3', 0, 3, -16.9, 39.89 * KJ), ('Al(OH)4-', -1, 4, -22.7, 42.3 * KJ)],
    'Cu2+': [('Cu2+', 2, 0, 0, 0), ('CuOH+', 1, 1, -8.0, 40.0), ('Cu(OH)2', 0, 2, -13.68, 80.0), ('Cu(OH)3-', -1, 3, -26.9, 120.0), ('Cu(OH)42-', -2, 4, -39.6, 160.0)],
    'Zn2+': [('Zn2+', 2, 0, 0, 0), ('ZnOH+', 1, 1, -8.96, 13.4 * KJ), ('Zn(OH)2', 0, 2, -16.9, 90.0), ('Zn(OH)3-', -1, 3, -28.4, 125.0),
              ('Zn(OH)42-', -2, 4, -41.2, 170.0)],
    'Pb2+': [('Pb2+', 2, 0, 0, 0), ('PbOH+', 1, 1, -7.71, 50.0), ('Pb(OH)2', 0, 2, -17.12, 90.0), ('Pb(OH)3-', -1, 3, -28.06, 120.0)],
    'Cl-': [('Cl-', -1, 0, 0, 0)], 'Br-': [('Br-', -1, 0, 0, 0)], 'I-': [('I-', -1, 0, 0, 0)], 'NO3-': [('NO3-', -1, 0, 0, 0)],
    'MnO4-': [('MnO4-', -1, 0, 0, 0)], 'S2O32-': [('S2O32-', -2, 0, 0, 0)], 'S4O62-': [('S4O62-', -2, 0, 0, 0)],
    'Carbonate': [('CO2', 0, 0, 0, 0), ('HCO3-', -1, 1, -6.352, 2.177 * KJ), ('CO32-', -2, 2, -16.681, 5.738 * KJ)],
    'Phosphate': [('H3PO4', 0, 0, 0, 0), ('H2PO4-', -1, 1, -2.148, -8.0), ('HPO42-', -2, 2, -9.355, -3.9), ('PO43-', -3, 3, -21.701, 10.9)],
    'Sulfate': [('HSO4-', -1, 0, 0, 0), ('SO42-', -2, 1, -1.988, -3.85 * KJ)],
    'Ammonia': [('NH4+', 1, 0, 0, 0), ('NH3', 0, 1, -9.252, 12.48 * KJ)],
    'Acetate': [('CH3COOH', 0, 0, 0, 0), ('CH3COO-', -1, 1, -4.757, -0.4)],
    'Citrate': [('C6H8O7', 0, 0, 0, 0), ('C6H7O7-', -1, 1, -3.128, 4.1), ('C6H6O72-', -2, 2, -7.889, 6.3), ('C6H5O73-', -3, 3, -14.285, 2.9)],
    'Hypochlorite': [('HClO', 0, 0, 0, 0), ('ClO-', -1, 1, -7.53, 13.8)],
    **{name: [(name, 0, 0, 0, 0)] for name in ('O2', 'H2', 'Cl2', 'H2O2', 'I2', 'C6H12O6', 'C2H5OH', 'CH4N2O')},
}
# Ions that hold on to each other in water: (log K of the pair forming, its enthalpy), [W]. A pair of opposite charges of the same
# size conducts nothing, and it leaves room for more of the solid to dissolve.
PAIRS = {(plus, minus): (k, heat * KJ) for plus, rows in {
    'Na+': (('CO32-', 1.27, 8.91), ('HCO3-', -0.25, -1.0), ('SO42-', 0.7, 1.12), ('HPO42-', 0.29, 0)),
    'K+': (('SO42-', 0.85, 2.25), ('HPO42-', 0.29, 0)), 'NH4+': (('SO42-', 1.11, 0),),
    'Ca2+': (('CO32-', 3.224, 3.545), ('HCO3-', 1.106, 2.69), ('SO42-', 2.25, 1.325), ('PO43-', 6.459, 3.1), ('HPO42-', 2.739, 3.3),
             ('H2PO4-', 1.408, 3.4)),
    'Mg2+': (('CO32-', 2.98, 2.713), ('HCO3-', 1.07, 0.79), ('SO42-', 2.37, 4.55), ('PO43-', 6.589, 3.1), ('HPO42-', 2.87, 3.3),
             ('H2PO4-', 1.513, 3.4)),
    'Ba2+': (('CO32-', 2.71, 3.55), ('HCO3-', 0.982, 5.56), ('SO42-', 2.7, 0)),
    'Mn2+': (('Cl-', 0.61, 0), ('CO32-', 4.9, 0), ('HCO3-', 1.95, 0), ('SO42-', 2.25, 3.37)),
    'Fe2+': (('Cl-', 0.14, 0), ('CO32-', 4.38, 0), ('HCO3-', 2.0, 0), ('SO42-', 2.25, 3.23), ('HPO42-', 3.6, 0), ('H2PO4-', 2.7, 0)),
    'Fe3+': (('Cl-', 1.48, 5.6), ('SO42-', 4.04, 3.91), ('HPO42-', 5.43, 5.76), ('H2PO4-', 5.43, 0)), 'Al3+': (('SO42-', 3.5, 2.29),),
    'Cu2+': (('CO32-', 6.73, 0), ('HCO3-', 2.7, 0), ('Cl-', 0.43, 8.65), ('SO42-', 2.31, 1.22)),
    'Zn2+': (('CO32-', 5.3, 0), ('HCO3-', 2.1, 0), ('Cl-', 0.43, 7.79), ('SO42-', 2.37, 1.36)),
    'Pb2+': (('CO32-', 7.24, 0), ('HCO3-', 2.9, 0), ('Cl-', 1.6, 4.38), ('SO42-', 2.75, 0)),
    'Ag+': (('Cl-', 3.27, -2.68), ('SO42-', 1.29, 1.49))}.items() for minus, k, heat in rows}
# Formation enthalpy of the first of each family in water, [C]
HEAT = {'Na+': -240.1, 'K+': -252.4, 'Ca2+': -542.8, 'Mg2+': -466.9, 'Ba2+': -537.6, 'Mn2+': -220.8, 'Ag+': 105.6, 'Fe2+': -89.1,
        'Fe3+': -48.5, 'Al3+': -531.0, 'Cu2+': 64.8, 'Zn2+': -153.9, 'Pb2+': -1.7, 'Cl-': -167.2, 'Br-': -121.6, 'I-': -55.2,
        'NO3-': -207.4, 'MnO4-': -541.4, 'S2O32-': -652.3, 'S4O62-': -1224.2, 'Carbonate': -413.8, 'Phosphate': -1288.3,
        'Sulfate': -893.2, 'Ammonia': -132.5, 'Acetate': -485.6, 'Citrate': -1520.9, 'Hypochlorite': -120.9, 'O2': -12.1, 'H2': -4.2,
        'Cl2': -23.4, 'H2O2': -191.2, 'I2': 22.6, 'C6H12O6': -1263.1, 'C2H5OH': -288.3, 'CH4N2O': -319.2}
WATER = -285.8, -13.998, 55.8       # formation enthalpy, log of its own ion product, enthalpy of that

# Solids: (what one piece is, in ions or molecules that dissolve; H+ it takes to dissolve; log K; enthalpy of dissolving), [W].
# A log K of None: it does not dissolve by itself. A dict stands for a very soluble salt, by the g/L that water holds [C].
SOLIDS = {
    'CaCO3': ({'Ca2+': 1, 'CO32-': 1}, 0, -8.48, -2.297 * KJ), 'CaSO4(H2O)2': ({'Ca2+': 1, 'SO42-': 1}, 0, -4.58, -0.109 * KJ),
    'Ca(OH)2': ({'Ca2+': 1}, 2, 22.8, -31.0 * KJ), 'Ca5(PO4)3OH': ({'Ca2+': 5, 'HPO42-': 3}, 4, -3.421, -36.155 * KJ),
    'BaSO4': ({'Ba2+': 1, 'SO42-': 1}, 0, -9.97, 6.35 * KJ), 'BaCO3': ({'Ba2+': 1, 'CO32-': 1}, 0, -8.562, 0.703 * KJ),
    'AgCl': ({'Ag+': 1, 'Cl-': 1}, 0, -9.75, 15.652 * KJ), 'AgBr': ({'Ag+': 1, 'Br-': 1}, 0, -12.27, 20.17 * KJ),
    'AgI': ({'Ag+': 1, 'I-': 1}, 0, -16.07, 26.82 * KJ), 'Ag2CO3': ({'Ag+': 2, 'CO32-': 1}, 0, -11.07, 9.53 * KJ),
    'PbI2': ({'Pb2+': 1, 'I-': 2}, 0, -8.07, 15.16 * KJ), 'PbSO4': ({'Pb2+': 1, 'SO42-': 1}, 0, -7.79, 2.15 * KJ),
    'PbCl2': ({'Pb2+': 1, 'Cl-': 2}, 0, -4.77, 5.6 * KJ), 'PbCO3': ({'Pb2+': 1, 'CO32-': 1}, 0, -13.13, 4.86 * KJ),
    'Mg(OH)2': ({'Mg2+': 1}, 2, 16.84, -27.1 * KJ), 'MgCO3(H2O)3': ({'Mg2+': 1, 'CO32-': 1}, 0, -5.621, -5.789 * KJ),
    'MgNH4PO4(H2O)6': ({'Mg2+': 1, 'NH4+': 1, 'PO43-': 1}, 0, -13.26, 5.5 * KJ), 'MgO': ({'Mg2+': 1}, 2, 21.51, -36.135 * KJ),
    'Cu(OH)2': ({'Cu2+': 1}, 2, 8.64, -15.25 * KJ), 'Cu2(OH)2CO3': ({'Cu2+': 2, 'HCO3-': 1}, 3, 5.15, -19.76 * KJ),
    'Zn(OH)2': ({'Zn2+': 1}, 2, 11.5, -91.0), 'ZnCO3': ({'Zn2+': 1, 'CO32-': 1}, 0, -10.0, -4.36 * KJ),
    'Fe(OH)2': ({'Fe2+': 1}, 2, 12.85, -88.0), 'FeCO3': ({'Fe2+': 1, 'CO32-': 1}, 0, -10.45, -10.4),
    'Fe(OH)3': ({'Fe3+': 1}, 3, 4.891, -85.0), 'FePO4(H2O)2': ({'Fe3+': 1, 'PO43-': 1}, 0, -26.4, -2.03 * KJ),
    'Al(OH)3': ({'Al3+': 1}, 3, 10.8, -26.5 * KJ),
    'NaCl': ({'Na+': 1, 'Cl-': 1}, 0, {'g': 359}, 3.9), 'KNO3': ({'K+': 1, 'NO3-': 1}, 0, {'g': 380}, 34.9),
    'NaHCO3': ({'Na+': 1, 'HCO3-': 1}, 0, {'g': 103}, 16.7), 'NH4Cl': ({'NH4+': 1, 'Cl-': 1}, 0, {'g': 395}, 14.8),
    'CuSO4(H2O)5': ({'Cu2+': 1, 'SO42-': 1}, 0, {'g': 350}, 6.0),
    **{name: ({}, 0, None, heat) for name, heat in
       {'Mg': 0.0, 'Al': 0.0, 'Zn': 0.0, 'Fe': 0.0, 'Cu': 0.0, 'Ag': 0.0, 'MnO2': -520.0, 'CaO': -634.9}.items()},     # their formation enthalpy
}
METALS = ('Mg', 'Al', 'Zn', 'Fe', 'Cu', 'Ag')       # pieces that lie on the bottom
DENSE = {'Mg': 1.74, 'Al': 2.7, 'Zn': 7.14, 'Fe': 7.87, 'Cu': 8.96, 'Ag': 10.5, 'MnO2': 5.0, 'CaO': 3.3, 'AgCl': 5.6, 'BaSO4': 4.5, 'PbI2': 6.2}

# How much the enthalpy of a reaction grows with each degree, kJ/mol/K. Fitted to the curves of [W], within 0.015 of the log of K up to 95 C.
BEND = {'HCO3-': -0.331, 'CO32-': -0.618, 'H2O': -0.167, 'CaCO3': -0.357, 'CaSO4(H2O)2': -0.208}

# Gases: (family, member, mol/L at 1 atm, how fast that falls with warmth in K, how that bends), [S]. Oxygen after Benson and Krause,
# as in the tables of the USGS, carbon dioxide after Plummer and Busenberg. The share of each in air.
GASES = {'CO2': ('Carbonate', 'CO2', 3.417e-2, 2413, 19.5), 'O2': ('O2', 'O2', 1.272e-3, 1475, 22.9), 'H2': ('H2', 'H2', 7.8e-4, 500),
         'Cl2': ('Cl2', 'Cl2', 9.3e-2, 2300), 'NH3': ('Ammonia', 'NH3', 59.0, 4200)}
AIR = {'O2': 0.2095, 'CO2': 4.2e-4}

# mS/cm of 1 mol/L, [C], for liquids that conduct
CONDUCT = {'H+': 349.65, 'OH-': 198.0, 'Na+': 50.08, 'K+': 73.48, 'Ca2+': 118.9, 'Mg2+': 106.0, 'Ba2+': 127.2, 'Mn2+': 107.0, 'Ag+': 61.9,
           'Fe2+': 108.0, 'Fe3+': 204.0, 'Al3+': 183.0, 'Cu2+': 107.2, 'Zn2+': 105.6, 'Pb2+': 142.0, 'Cl-': 76.31, 'Br-': 78.1, 'I-': 76.8,
           'NO3-': 71.42, 'MnO4-': 61.3, 'S2O32-': 170.0, 'S4O62-': 133.0, 'HCO3-': 44.5, 'CO32-': 138.6, 'H2PO4-': 36.0, 'HPO42-': 114.0,
           'PO43-': 278.4, 'HSO4-': 52.0, 'SO42-': 160.0, 'NH4+': 73.5, 'CH3COO-': 40.9, 'C6H7O7-': 30.0, 'C6H6O72-': 90.0, 'C6H5O73-': 210.6,
           'ClO-': 52.0}

FAMILIES.update(nature.FAMILIES)
HEAT.update(nature.HEAT)
SOLIDS.update(nature.SOLIDS)
DENSE.update(nature.DENSE)
GASES.update(nature.GASES)
AIR.update(nature.AIR)
CONDUCT.update(nature.CONDUCT)

# ---- what people add: {formula: (name, what it becomes in water, state, formation enthalpy or None, what to know)}
# In water: families and solids with their number. H+ and water follow from the charge, so they are not written.


def _salt(text):
    out = {}
    for word in text.split():
        num, _, name = word.rpartition('*')
        out[name] = out.get(name, 0) + float(num or 1)
    return out


S, L, A, G = 'Solid', 'Liquid', 'In water', 'Gas'
CHEMICALS = {k: (n, _salt(w), s, h, t) for k, n, w, s, h, t in (
    ('HCl', "Hydrochloric acid", "Cl-", A, None, "A strong acid: all of it splits into H+ and Cl-. Stomach acid is a weak solution of it. Corrosive."),
    ('H2SO4', "Sulfuric acid", "Sulfate", L, -814.0, "A strong acid that gives off two H+, and a lot of heat when it meets water. Battery acid. Very corrosive."),
    ('HNO3', "Nitric acid", "NO3-", A, None, "A strong acid. In this library it only acts as an acid, not as an oxidizer. Corrosive."),
    ('H3PO4', "Phosphoric acid", "Phosphate", A, None, "A medium acid with three H+. Gives cola its bite and removes rust."),
    ('CH3COOH', "Acetic acid", "Acetate", L, -484.0, "The acid in vinegar, which has about 50 g/L. Weak: only a small part splits off its H+ at a time."),
    ('C6H8O7', "Citric acid", "Citrate", S, -1543.8, "The acid of lemons. Weak, with three H+. Used to descale kettles."),
    ('NaOH', "Sodium hydroxide", "Na+", S, -425.8, "Lye, a strong base. Dissolving it gives off much heat. Corrosive."),
    ('KOH', "Potassium hydroxide", "K+", S, -424.6, "A strong base like lye, and the electrolyte of alkaline batteries. Corrosive."),
    ('Ca(OH)2', "Calcium hydroxide", "Ca(OH)2", S, None, "Slaked lime. Only about 1.7 g/L dissolves, which is limewater. The rest stays a white powder."),
    ('Mg(OH)2', "Magnesium hydroxide", "Mg(OH)2", S, None, "Milk of magnesia. Hardly dissolves, but dissolves away in acid, so it settles a sour stomach."),
    ('NH3', "Ammonia", "Ammonia", A, None, "A weak base and a sharp smelling gas that dissolves very well. Household ammonia. Never mix it with bleach."),
    ('Na2CO3', "Sodium carbonate", "2*Na+ Carbonate", S, -1130.7, "Washing soda, a base. Makes hard water soft by taking out its calcium."),
    ('NaHCO3', "Sodium bicarbonate", "Na+ Carbonate", S, -950.8, "Baking soda. A mild base that fizzes with every acid."),
    ('CaCO3', "Calcium carbonate", "CaCO3", S, None, "Chalk, limestone, eggshell and kettle scale. Hardly dissolves in water, but fizzes away in acid."),
    ('NaCl', "Sodium chloride", "Na+ Cl-", S, -411.2, "Table salt. Its ions make water conduct electricity."),
    ('KCl', "Potassium chloride", "K+ Cl-", S, -436.8, "A salt used as fertilizer and in salt substitutes."),
    ('CaCl2', "Calcium chloride", "Ca2+ 2*Cl-", S, -795.4, "Road salt and desiccant. Gives off much heat when it dissolves."),
    ('MgCl2', "Magnesium chloride", "Mg2+ 2*Cl-", S, -641.3, "The salt that makes sea water bitter. Very warm when it dissolves."),
    ('MgSO4', "Magnesium sulfate", "Mg2+ Sulfate", S, -1284.9, "Epsom salt, without the water in its crystals."),
    ('Na2SO4', "Sodium sulfate", "2*Na+ Sulfate", S, -1387.1, "A salt that conducts well without taking part, so it suits the electrolysis of water."),
    ('K2SO4', "Potassium sulfate", "2*K+ Sulfate", S, -1437.8, "A potassium fertilizer."),
    ('NaNO3', "Sodium nitrate", "Na+ NO3-", S, -467.9, "A salt that dissolves very well. Gets cold when it dissolves."),
    ('KNO3', "Potassium nitrate", "K+ NO3-", S, -494.6, "A fertilizer. Hot water holds far more of it than cold water, so it forms crystals on cooling."),
    ('NH4Cl', "Ammonium chloride", "Ammonia Cl-", S, -314.4, "The electrolyte of old dry cells. Gets cold when it dissolves."),
    ('Ca(NO3)2', "Calcium nitrate", "Ca2+ 2*NO3-", S, -938.2, "A fertilizer that gives calcium and nitrate."),
    ('BaCl2', "Barium chloride", "Ba2+ 2*Cl-", S, -858.6, "Shows sulfate, because it makes a white solid with it. Toxic."),
    ('AgNO3', "Silver nitrate", "Ag+ NO3-", S, -124.4, "Shows chloride, because it makes a white solid with it. Stains the skin."),
    ('CuSO4', "Copper sulfate", "Cu2+ Sulfate", S, -771.4, "Bright blue in water. Used for copper plating and against algae. Harms fish."),
    ('CuCl2', "Copper chloride", "Cu2+ 2*Cl-", S, -220.1, "A blue-green copper salt."),
    ('ZnSO4', "Zinc sulfate", "Zn2+ Sulfate", S, -982.8, "A colorless zinc salt, used in zinc cells and as a supplement."),
    ('ZnCl2', "Zinc chloride", "Zn2+ 2*Cl-", S, -415.1, "A zinc salt used in dry cells and as solder flux."),
    ('FeSO4', "Iron(II) sulfate", "Fe2+ Sulfate", S, -928.4, "Pale green. Air slowly turns it into rust colored iron(III)."),
    ('FeCl3', "Iron(III) chloride", "Fe3+ 3*Cl-", S, -399.5, "Yellow-brown and quite acidic. Etches the copper of circuit boards and clears waste water."),
    ('AlCl3', "Aluminum chloride", "Al3+ 3*Cl-", S, -704.2, "Acidic in water. Its hydroxide flakes clear dirty water."),
    ('Al2(SO4)3', "Aluminum sulfate", "2*Al3+ 3*Sulfate", S, None, "Alum of the waterworks. Makes flakes that carry dirt down."),
    ('Pb(NO3)2', "Lead(II) nitrate", "Pb2+ 2*NO3-", S, None, "Known from the golden rain experiment. Toxic."),
    ('KI', "Potassium iodide", "K+ I-", S, -327.9, "A salt that becomes brown iodine when it is oxidized. In iodized salt."),
    ('NaBr', "Sodium bromide", "Na+ Br-", S, -361.1, "A salt like table salt, with bromide."),
    ('KMnO4', "Potassium permanganate", "K+ MnO4-", S, -837.2, "Deep purple, even with very little of it. A strong oxidizer."),
    ('MnSO4', "Manganese(II) sulfate", "Mn2+ Sulfate", S, None, "Almost colorless. What permanganate turns into in acid."),
    ('Na2S2O3', "Sodium thiosulfate", "2*Na+ S2O32-", S, -1123.0, "Takes away iodine and chlorine at once. Photographic fixer."),
    ('H2O2', "Hydrogen peroxide", "H2O2", L, -187.8, "Falls apart into water and oxygen, slowly by itself and fast with a catalyst. The drugstore kind has 30 g/L."),
    ('NaClO', "Sodium hypochlorite", "Na+ Hypochlorite", A, None, "Bleach, which has about 50 g/L. Never mix it with acids or ammonia, because toxic gas comes off."),
    ('I2', "Iodine", "I2", S, 0.0, "Brown in water, and deep blue with starch. Dissolves poorly by itself."),
    ('CO2', "Carbon dioxide", "Carbonate", G, -393.5, "The gas in soda. Part of it is carbonic acid in water."),
    ('O2', "Oxygen", "O2", G, 0.0, "Fish breathe what is dissolved. Water in contact with air holds about 9 mg/L at 20 C."),
    ('H2', "Hydrogen", "H2", G, 0.0, "The lightest gas. Burns to water, and forms an explosive mix with air, so let it out into the open."),
    ('Cl2', "Chlorine", "Cl2", G, 0.0, "Kills germs in water at a few mg/L. The gas is toxic."),
    ('C6H12O6', "Glucose", "C6H12O6", S, -1273.3, "A sugar. Yeast turns it into alcohol and CO2."),
    ('C2H5OH', "Ethanol", "C2H5OH", L, -277.0, "Drinking alcohol, what yeast makes from sugar."),
    ('CH4N2O', "Urea", "CH4N2O", S, -334.2, "A fertilizer and the main waste in urine. Gets cold when it dissolves."),
    ('Mg', "Magnesium", "Mg", S, 0.0, "A light metal that gives away its electrons most easily of those here."),
    ('Al', "Aluminum", "Al", S, 0.0, "A metal that its oxide skin protects, until acid or lye takes the skin away."),
    ('Zn', "Zinc", "Zn", S, 0.0, "The metal that protects galvanized steel, and the negative side of many batteries."),
    ('Fe', "Iron", "Fe", S, 0.0, "Rusts when water and oxygen are both there."),
    ('Cu', "Copper", "Cu", S, 0.0, "Too noble to react with plain acids. Conducts very well."),
    ('Ag', "Silver", "Ag", S, 0.0, "A noble metal that comes out of its solutions as grey crystals."),
    ('MnO2', "Manganese dioxide", "MnO2", S, None, "A black powder that speeds up the decay of peroxide without being used up. In alkaline batteries."),
    ('CaO', "Calcium oxide", "CaO", S, None, "Quicklime. Gets very hot with water."),
    ('MgO', "Magnesium oxide", "MgO", S, None, "A white powder that dissolves in acid."),
    ('CaSO4', "Calcium sulfate", "CaSO4(H2O)2", S, None, "Gypsum, as in plaster and drywall. About 2 g/L dissolves."),
    ('BaSO4', "Barium sulfate", "BaSO4", S, None, "One of the least soluble salts. A white pigment."),
    ('AgCl', "Silver chloride", "AgCl", S, None, "A white solid that darkens in light, the basis of old photographs."),
    ('AgBr', "Silver bromide", "AgBr", S, None, "A cream colored solid."), ('AgI', "Silver iodide", "AgI", S, None, "A yellow solid, less soluble than the chloride and the bromide."),
    ('PbI2', "Lead(II) iodide", "PbI2", S, None, "Bright yellow crystals, the golden rain. Toxic."),
    ('PbSO4', "Lead(II) sulfate", "PbSO4", S, None, "The white solid that forms on both plates of a lead-acid battery while it gives power. Toxic."),
    ('Cu(OH)2', "Copper(II) hydroxide", "Cu(OH)2", S, None, "A pale blue jelly."),
    ('Cu2(OH)2CO3', "Copper carbonate", "Cu2(OH)2CO3", S, None, "Green malachite, close to the skin on old copper roofs."),
    ('Zn(OH)2', "Zinc hydroxide", "Zn(OH)2", S, None, "A white jelly that dissolves in acid and also in strong lye."),
    ('ZnCO3', "Zinc carbonate", "ZnCO3", S, None, "A white solid that fizzes away in acid."),
    ('Fe(OH)2', "Iron(II) hydroxide", "Fe(OH)2", S, None, "A dirty green solid that air turns brown."),
    ('Fe(OH)3', "Iron(III) hydroxide", "Fe(OH)3", S, None, "Fresh, wet rust. Brown flakes."),
    ('Al(OH)3', "Aluminum hydroxide", "Al(OH)3", S, None, "White flakes that catch dirt. Dissolves in acid and in lye."),
    ('MgNH4PO4', "Struvite", "MgNH4PO4(H2O)6", S, None, "Crystals that clog pipes in sewage plants. Also a slow fertilizer."),
    ('Ca5(PO4)3OH', "Hydroxyapatite", "Ca5(PO4)3OH", S, None, "The mineral of teeth and bones."),
    ('CH3COONa', "Sodium acetate", "Na+ Acetate", S, -708.8, "What vinegar and baking soda leave behind. The salt in reusable hand warmers."),
    ('Ca(CH3COO)2', "Calcium acetate", "Ca2+ 2*Acetate", S, None, "What is left when vinegar dissolves chalk."),
    ('Na3C6H5O7', "Sodium citrate", "3*Na+ Citrate", S, None, "The salt of citric acid. Used as a buffer in food."),
    ('Na3PO4', "Trisodium phosphate", "3*Na+ Phosphate", S, -1917.0, "A strong cleaner, and quite basic."),
    ('Na2HPO4', "Disodium phosphate", "2*Na+ Phosphate", S, -1748.1, "One half of the usual pH 7 buffer."),
    ('KH2PO4', "Potassium phosphate", "K+ Phosphate", S, -1568.3, "The other half of the pH 7 buffer, and a fertilizer."),
    ('Ca(HCO3)2', "Calcium bicarbonate", "Ca2+ 2*Carbonate", A, None, "What makes water hard. It exists only in water, and leaves scale when it is heated."),
    ('NaAl(OH)4', "Sodium aluminate", "Na+ Al3+", A, None, "Aluminum in strong lye."), ('NaI', "Sodium iodide", "Na+ I-", S, -287.8, "A salt like potassium iodide."),
    ('Na2S4O6', "Sodium tetrathionate", "2*Na+ S4O62-", S, None, "What thiosulfate becomes when it takes up iodine."),
    ('FeCl2', "Iron(II) chloride", "Fe2+ 2*Cl-", S, -341.8, "Pale green iron salt that air turns brown."),
    ('Fe2(SO4)3', "Iron(III) sulfate", "2*Fe3+ 3*Sulfate", S, None, "A yellow salt that clears waste water."),
    ('Cu(NO3)2', "Copper nitrate", "Cu2+ 2*NO3-", S, -302.9, "A blue copper salt."), ('Zn(NO3)2', "Zinc nitrate", "Zn2+ 2*NO3-", S, -483.7, "A colorless zinc salt."),
    ('Fe(NO3)2', "Iron(II) nitrate", "Fe2+ 2*NO3-", A, None, "Pale green in water."),
    ('Yeast', "Yeast", "Yeast", S, None, "Living cells. They ferment sugar, and their enzyme catalase breaks up peroxide."),
    ('Urease', "Urease", "Urease", S, None, "The enzyme in soil and soybeans that turns urea into ammonia."),
    ('Starch', "Starch", "Starch", S, None, "Turns deep blue with iodine, even with a trace of it."),
    ('Phenolphthalein', "Phenolphthalein", "Phenolphthalein", S, None, "An indicator: colorless below pH 8.2 and pink above. A pinch is enough, such as 0.02 g/L."),
    ('Bromothymol', "Bromothymol blue", "Bromothymol", S, None, "An indicator: yellow in acids, green when neutral, blue in bases. A pinch is enough."),
    ('Methylorange', "Methyl orange", "Methylorange", S, None, "An indicator: red below pH 3.1 and yellow above 4.4. A pinch is enough."),
    ('Universal', "Universal indicator", "Universal", S, None, "A mix of indicators with a color for every pH, from red over green to violet. A pinch is enough."),
)}
CHEMICALS.update({k: (n, _salt(w), s, h, t) for k, n, w, s, h, t in nature.CHEMICALS})
LOOSE = (*nature.LOOSE, 'Yeast', 'Urease', 'Starch', 'Phenolphthalein', 'Bromothymol', 'Methylorange', 'Universal')      # carried along whole, 100 g counts as a mole
ALSO = {'Vinegar': 'CH3COOH', 'Baking soda': 'NaHCO3', 'Salt': 'NaCl', 'Table salt': 'NaCl', 'Bleach': 'NaClO', 'Lye': 'NaOH', 'Chalk': 'CaCO3',
        'Sugar': 'C6H12O6', 'Alcohol': 'C2H5OH', 'Epsom salt': 'MgSO4', 'Washing soda': 'Na2CO3', 'Gypsum': 'CaSO4', 'Peroxide': 'H2O2',
        'CO(NH2)2': 'CH4N2O', 'CaSO4(H2O)2': 'CaSO4', 'CuSO4(H2O)5': 'CuSO4', 'MgNH4PO4(H2O)6': 'MgNH4PO4', 'NH4OH': 'NH3', 'HClO': 'NaClO',
        **{v[0]: k for k, v in CHEMICALS.items()}}
ALSO.update(nature.ALSO)
_ALSO = {k.lower(): v for k, v in ALSO.items()}


def find(text):
    """The formula in the library that a name or formula stands for, or None."""
    text = text.strip()
    return text if text in CHEMICALS else _ALSO.get(text.lower())


# ---- colors. How strongly each family takes red, green and blue out of the light, for 1 mol/L [E]

TAKES = {'Cu2+': (28.0, 6.0, 0.8), 'Fe3+': (2.0, 14.0, 70.0), 'Fe2+': (5.0, 1.2, 4.0), 'MnO4-': (900.0, 6000.0, 1500.0),
         'I2': (120.0, 700.0, 4000.0), 'Cl2': (6.0, 1.0, 30.0), 'Mn2+': (0.1, 0.6, 0.3), 'Yeast': (3.0, 5.0, 12.0), 'Hypochlorite': (0.3, 0.05, 0.8)}
SOLID_COLOR = {'Cu(OH)2': (0.25, 0.6, 0.9), 'Cu2(OH)2CO3': (0.1, 0.55, 0.4), 'Fe(OH)3': (0.45, 0.14, 0.03), 'Fe(OH)2': (0.2, 0.36, 0.25),
               'FePO4(H2O)2': (0.75, 0.65, 0.4), 'PbI2': (1.0, 0.72, 0.02), 'AgI': (0.95, 0.85, 0.4), 'AgBr': (0.95, 0.9, 0.7), 'MnO2': (0.03, 0.025, 0.02),
               'Cu': (0.7, 0.22, 0.09), 'Fe': (0.24, 0.24, 0.26), 'Zn': (0.45, 0.48, 0.52), 'Ag': (0.6, 0.6, 0.62), 'Mg': (0.6, 0.6, 0.6),
               'Al': (0.62, 0.63, 0.65), 'Ag2CO3': (0.8, 0.75, 0.4), 'FeCO3': (0.65, 0.58, 0.42), 'CuSO4(H2O)5': (0.05, 0.2, 0.85)}
WHITE = (0.93, 0.94, 0.95)
# Indicators: (pH, how strongly 0.01 g/L takes red, green and blue out)
TAKES.update(nature.TAKES)
SOLID_COLOR.update(nature.SOLID_COLOR)
INDICATORS = {
    'Phenolphthalein': ((8.2, (0, 0, 0)), (9.8, (0.05, 2.2, 0.7))),
    'Bromothymol': ((6.0, (0.05, 0.2, 2.4)), (7.0, (1.2, 0.2, 1.0)), (7.6, (2.6, 1.0, 0.1))),
    'Methylorange': ((3.1, (0.05, 2.2, 2.0)), (4.4, (0.02, 0.5, 2.4))),
    'Universal': ((2.0, (0.05, 2.6, 2.6)), (4.0, (0.02, 0.9, 2.6)), (6.0, (0.1, 0.15, 2.4)), (7.0, (1.4, 0.15, 1.6)), (9.0, (2.2, 0.6, 0.2)), (11.0, (1.6, 2.2, 0.1)),
                  (13.0, (0.9, 2.4, 0.3))),
}

# ---- reactions that take time: (id, families and solids on the left, on the right, speed, activation energy, order of each, what else counts)
# H+ and water are filled in from the charge and the oxygen. Speeds in mol/L and seconds. Orders: H+ and OH- count as activity.
CLOCKED = [(k, _salt(l), _salt(r), speed, energy, order, more) for k, l, r, speed, energy, order, more in (
    # Peroxide: with iodide 0.0115 /M/s at 25 C, 56 kJ [C, kinetics tables]; the rest [E]
    ('peroxide', "2*H2O2", "O2", 1e-8, 75, {'H2O2': 1}, {}),
    ('peroxide_mno2', "2*H2O2", "O2", 2.0, 58, {'H2O2': 1, 'MnO2': 1}, {}),
    ('peroxide_yeast', "2*H2O2", "O2", 6.0, 23, {'H2O2': 1, 'Yeast': 1}, {'hot': 50}),
    ('peroxide_iodide', "2*H2O2", "O2", 0.0115, 56, {'H2O2': 1, 'I-': 1}, {'above': 6.0}),
    ('iodine_clock', "H2O2 2*I-", "I2", 0.0115, 56, {'H2O2': 1, 'I-': 1}, {'below': 6.0}),
    ('iodine_thio', "I2 2*S2O32-", "2*I- S4O62-", 1e6, 20, {'I2': 1, 'S2O32-': 1}, {}),
    ('chlorine_water', "Cl2", "Hypochlorite Cl-", 20.0, 60, {'Cl2': 1}, {'balance': 4.0e-4}),
    ('bleach_peroxide', "Hypochlorite H2O2", "Cl- O2", 1e3, 30, {'Hypochlorite': 1, 'H2O2': 1}, {}),
    ('bleach_iodide', "Hypochlorite 2*I-", "Cl- I2", 1e6, 20, {'Hypochlorite': 1, 'I-': 1}, {'below': 8.0}),
    ('chlorine_iodide', "Cl2 2*I-", "2*Cl- I2", 1e6, 20, {'Cl2': 1, 'I-': 1}, {}),
    ('bleach_iron', "Hypochlorite 2*Fe2+", "Cl- 2*Fe3+", 1e4, 30, {'Hypochlorite': 1, 'Fe2+': 1}, {}),
    # Singer and Stumm: 8e13 /M2/atm/min with OH- squared, here per mol/L of O2
    ('iron_air', "4*Fe2+ O2", "4*Fe3+", 2.5e14, 96, {'Fe2+': 1, 'O2': 1, 'OH-': 2}, {}),
    ('fenton', "2*Fe2+ H2O2", "2*Fe3+", 63.0, 40, {'Fe2+': 1, 'H2O2': 1}, {}),
    ('iron_iodide', "2*Fe3+ 2*I-", "2*Fe2+ I2", 20.0, 50, {'Fe3+': 1, 'I-': 2}, {'below': 4.0}),
    ('permanganate_iron', "MnO4- 5*Fe2+", "Mn2+ 5*Fe3+", 1e4, 30, {'MnO4-': 1, 'Fe2+': 1}, {'below': 4.0}),
    ('permanganate_peroxide', "2*MnO4- 5*H2O2", "2*Mn2+ 5*O2", 30.0, 40, {'MnO4-': 1, 'H2O2': 1}, {'below': 4.0}),
    ('permanganate_iodide', "2*MnO4- 10*I-", "2*Mn2+ 5*I2", 1e4, 30, {'MnO4-': 1, 'I-': 1}, {'below': 4.0}),
    # Metals, as small pieces [E]
    ('mg_acid', "Mg", "Mg2+ H2", 0.8, 25, {'Mg': 1, 'H+': 1}, {}), ('zn_acid', "Zn", "Zn2+ H2", 0.02, 45, {'Zn': 1, 'H+': 1}, {}),
    ('fe_acid', "Fe", "Fe2+ H2", 0.004, 50, {'Fe': 1, 'H+': 1}, {}), ('al_acid', "2*Al", "2*Al3+ 3*H2", 0.004, 55, {'Al': 1, 'H+': 1}, {}),
    ('al_lye', "2*Al", "2*Al3+ 3*H2", 0.01, 55, {'Al': 1, 'OH-': 1}, {}),
    ('mg_cu', "Mg Cu2+", "Mg2+ Cu", 1.0, 25, {'Mg': 1, 'Cu2+': 1}, {}), ('zn_cu', "Zn Cu2+", "Zn2+ Cu", 0.15, 30, {'Zn': 1, 'Cu2+': 1}, {}),
    ('fe_cu', "Fe Cu2+", "Fe2+ Cu", 0.05, 35, {'Fe': 1, 'Cu2+': 1}, {}), ('cu_ag', "Cu 2*Ag+", "Cu2+ 2*Ag", 0.1, 30, {'Cu': 1, 'Ag+': 1}, {}),
    ('zn_ag', "Zn 2*Ag+", "Zn2+ 2*Ag", 0.3, 30, {'Zn': 1, 'Ag+': 1}, {}), ('fe_ag', "Fe 2*Ag+", "Fe2+ 2*Ag", 0.1, 30, {'Fe': 1, 'Ag+': 1}, {}),
    ('zn_fe', "Zn Fe2+", "Zn2+ Fe", 0.01, 40, {'Zn': 1, 'Fe2+': 1}, {}), ('mg_zn', "Mg Zn2+", "Mg2+ Zn", 0.2, 30, {'Mg': 1, 'Zn2+': 1}, {}),
    ('cu_fe3', "Cu 2*Fe3+", "Cu2+ 2*Fe2+", 0.03, 40, {'Cu': 1, 'Fe3+': 1}, {}), ('fe_fe3', "Fe 2*Fe3+", "3*Fe2+", 0.1, 35, {'Fe': 1, 'Fe3+': 1}, {}),
    ('rust', "4*Fe 3*O2", "4*Fe(OH)3", 0.003, 45, {'Fe': 1, 'O2': 1}, {'salty': True}),
    ('lime', "CaO", "Ca(OH)2", 0.02, 30, {'CaO': 1}, {}),
    ('ferment', "C6H12O6", "2*C2H5OH 2*Carbonate", 6e-4, 60, {'C6H12O6': 1, 'Yeast': 1}, {'hot': 42}),
    ('urease', "CH4N2O", "2*Ammonia Carbonate", 0.02, 40, {'CH4N2O': 1, 'Urease': 1}, {'hot': 65}),
)]

CLOCKED += [(k, _salt(l), _salt(r), speed, energy, order, more) for k, l, r, speed, energy, order, more in nature.CLOCKED]

# Half reactions at electrodes: (what is made less of, what is made more of, electrons, volts, extra volts that it takes [E]).
# Written the way that takes electrons up. H+ and water follow. [V]
HALVES = {
    'Mg': ("Mg2+", "Mg", 2, -2.372, 0.0), 'Al': ("Al3+", "Al", 3, -1.662, 0.6), 'Zn': ("Zn2+", "Zn", 2, -0.762, 0.0),
    'Fe': ("Fe2+", "Fe", 2, -0.447, 0.05), 'Pb': ("Pb2+", "Pb", 2, -0.126, 0.0), 'Cu': ("Cu2+", "Cu", 2, 0.342, 0.0), 'Ag': ("Ag+", "Ag", 1, 0.800, 0.0),
    'H2': ("", "H2", 2, 0.0, 0.0), 'O2': ("O2", "", 4, 1.229, 0.0), 'Cl2': ("Cl2", "2*Cl-", 2, 1.396, 0.05), 'I2': ("I2", "2*I-", 2, 0.536, 0.05),
    'Fe3': ("Fe3+", "Fe2+", 1, 0.771, 0.05),
}
# Electrodes: (name, metal that it is made of or None, extra volts to make hydrogen and oxygen on it [E], text)
ELECTRODES = {
    'CARBON': ("Graphite", None, 0.45, 0.6, "Carbon rod, as in pencils and dry cells. Does not dissolve"),
    'PLATINUM': ("Platinum", None, 0.05, 0.4, "Noble metal that makes gases with the least extra voltage"),
    'STEEL': ("Stainless Steel", None, 0.35, 0.45, "Cheap and sturdy, best in alkaline water"),
    'COPPER': ("Copper", 'Cu', 0.45, 0.6, "Dissolves as the anode and is plated as the cathode"),
    'ZINC': ("Zinc", 'Zn', 0.7, 0.7, "Gives away electrons easily, the anode of many batteries"),
    'IRON': ("Iron", 'Fe', 0.4, 0.5, "Dissolves as the anode"), 'SILVER': ("Silver", 'Ag', 0.45, 0.6, "For silver plating"),
    'MAGNESIUM': ("Magnesium", 'Mg', 0.6, 0.7, "Gives the highest voltage as an anode"),
    'ALUMINIUM': ("Aluminum", 'Al', 0.6, 0.7, "Its oxide skin costs it part of its voltage"),
}

# ---- the tree: (equation, kind, how it runs, conditions, what happens and why)
# How: EQ for balances that settle by themselves, CELL for electrodes, otherwise ids of CLOCKED.
KINDS = {'NEUTRAL': "Acid and base", 'GAS': "Makes a gas", 'SOLID': "Makes a solid", 'DISSOLVE': "Dissolves a solid", 'REDOX': "Trades electrons",
         'METAL': "Metal and its ions", 'DECAY': "Falls apart", 'LIFE': "Enzymes and cells", 'CELL': "Driven by current"}
REACTIONS = [
    ("HCl + NaOH -> NaCl + H2O", 'NEUTRAL', 'EQ', "At once", "H+ from the acid and OH- from the base become water. What is left is table salt. It warms up by 56 kJ for each mole."),
    ("H2SO4 + 2 NaOH -> Na2SO4 + 2 H2O", 'NEUTRAL', 'EQ', "At once", "Each sulfuric acid needs two of the base, because it has two H+ to give."),
    ("HNO3 + KOH -> KNO3 + H2O", 'NEUTRAL', 'EQ', "At once", "A strong acid and a strong base give a salt and water."),
    ("CH3COOH + NaOH -> CH3COONa + H2O", 'NEUTRAL', 'EQ', "At once", "Vinegar against lye. With equal amounts the water ends up slightly basic, because acetate takes back a few H+."),
    ("H3PO4 + 3 NaOH -> Na3PO4 + 3 H2O", 'NEUTRAL', 'EQ', "At once", "The three H+ leave one after the other, at pH 2, 7 and 12. In between, the pH hardly moves. That is a buffer."),
    ("NH3 + HCl -> NH4Cl", 'NEUTRAL', 'EQ', "At once", "Ammonia picks up the H+ and becomes ammonium."),
    ("Mg(OH)2 + 2 HCl -> MgCl2 + 2 H2O", 'NEUTRAL', 'EQ', "Seconds", "The acid dissolves the white powder until it is used up. Antacids work this way."),
    ("Ca(OH)2 + 2 HCl -> CaCl2 + 2 H2O", 'NEUTRAL', 'EQ', "Seconds", "Slaked lime neutralizes acid, as on sour soil."),
    ("MgO + 2 HCl -> MgCl2 + H2O", 'NEUTRAL', 'EQ', "Seconds", "An oxide of a metal acts as a base."),
    ("NaHCO3 + HCl -> NaCl + H2O + CO2", 'GAS', 'EQ', "At once", "H+ turns bicarbonate into CO2. More of it forms than water can hold, so it bubbles out."),
    ("NaHCO3 + CH3COOH -> CH3COONa + H2O + CO2", 'GAS', 'EQ', "At once", "The baking soda volcano. It gets a little colder, because the reaction takes in heat."),
    ("3 NaHCO3 + C6H8O7 -> Na3C6H5O7 + 3 H2O + 3 CO2", 'GAS', 'EQ', "At once", "What makes fizzy tablets fizz. Dry, the two do nothing. Water lets them meet."),
    ("Na2CO3 + 2 HCl -> 2 NaCl + H2O + CO2", 'GAS', 'EQ', "At once", "The first half of the acid only makes bicarbonate. Bubbles come with the second half."),
    ("CaCO3 + 2 HCl -> CaCl2 + H2O + CO2", 'GAS', 'EQ', "Seconds", "The test for limestone. The solid dissolves and fizzes."),
    ("CaCO3 + 2 CH3COOH -> Ca(CH3COO)2 + H2O + CO2", 'GAS', 'EQ', "Seconds", "Vinegar takes scale out of a kettle and the shell off an egg."),
    ("NH4Cl + NaOH -> NaCl + NH3 + H2O", 'GAS', 'EQ', "At once", "The base takes H+ from ammonium, and ammonia is left. Most stays dissolved, but you would smell it."),
    ("2 NaClO + 4 HCl -> 2 NaCl + 2 Cl2 + 2 H2O", 'GAS', 'chlorine_water', "At once in acid", "Why bleach must never meet acid: toxic chlorine comes off."),
    ("CaCl2 + Na2CO3 -> CaCO3 + 2 NaCl", 'SOLID', 'EQ', "Seconds", "Calcium and carbonate hold on to each other more than to water, so chalk clouds the water and settles. Washing soda softens water this way."),
    ("Ca(OH)2 + CO2 -> CaCO3 + H2O", 'SOLID', 'EQ', "Seconds", "The limewater test: CO2 turns clear limewater milky. Much more CO2 clears it again."),
    ("CaCO3 + H2O + CO2 -> Ca(HCO3)2", 'DISSOLVE', 'EQ', "Slow", "Water with CO2 dissolves limestone. It makes caves and hard water. When the CO2 leaves, the scale comes back."),
    ("AgNO3 + NaCl -> AgCl + NaNO3", 'SOLID', 'EQ', "At once", "The test for chloride. A white cloud shows even a trace."),
    ("AgNO3 + NaBr -> AgBr + NaNO3", 'SOLID', 'EQ', "At once", "A cream colored cloud shows bromide."), ("AgNO3 + KI -> AgI + KNO3", 'SOLID', 'EQ', "At once", "A yellow cloud shows iodide."),
    ("BaCl2 + Na2SO4 -> BaSO4 + 2 NaCl", 'SOLID', 'EQ', "At once", "The test for sulfate. The white solid does not dissolve in acid either."),
    ("Pb(NO3)2 + 2 KI -> PbI2 + 2 KNO3", 'SOLID', 'EQ', "At once", "The golden rain. Hot water dissolves the yellow solid, and glittering crystals fall when it cools."),
    ("Pb(NO3)2 + Na2SO4 -> PbSO4 + 2 NaNO3", 'SOLID', 'EQ', "At once", "The white solid that also forms inside lead-acid batteries."),
    ("CaCl2 + Na2SO4 -> CaSO4 + 2 NaCl", 'SOLID', 'EQ', "Only with a lot of both", "Gypsum falls out once there is more than about 2 g/L."),
    ("CuSO4 + 2 NaOH -> Cu(OH)2 + Na2SO4", 'SOLID', 'EQ', "At once", "The clear blue becomes a pale blue jelly. Acid brings the clear blue back."),
    ("2 CuSO4 + 2 Na2CO3 + H2O -> Cu2(OH)2CO3 + 2 Na2SO4 + CO2", 'SOLID', 'EQ', "Seconds", "A green solid like the skin on old copper roofs, with some CO2."),
    ("FeSO4 + 2 NaOH -> Fe(OH)2 + Na2SO4", 'SOLID', 'EQ', "At once", "A green solid. Air turns it brown within minutes."),
    ("FeCl3 + 3 NaOH -> Fe(OH)3 + 3 NaCl", 'SOLID', 'EQ', "At once", "Brown flakes, the same as fresh rust."),
    ("AlCl3 + 3 NaOH -> Al(OH)3 + 3 NaCl", 'SOLID', 'EQ', "At once", "White flakes that carry dirt down, as in waterworks. More lye dissolves them again."),
    ("Al(OH)3 + NaOH -> NaAl(OH)4", 'DISSOLVE', 'EQ', "Above pH 10", "Aluminum hydroxide also acts as an acid. Then it is part of an ion and dissolves."),
    ("ZnSO4 + 2 NaOH -> Zn(OH)2 + Na2SO4", 'SOLID', 'EQ', "At once", "A white jelly that dissolves in acid and also in much lye."),
    ("ZnSO4 + Na2CO3 -> ZnCO3 + Na2SO4", 'SOLID', 'EQ', "At once", "A white solid. Acid makes it fizz."),
    ("MgCl2 + 2 NaOH -> Mg(OH)2 + 2 NaCl", 'SOLID', 'EQ', "Above pH 10", "Milk of magnesia. Magnesium is won from sea water this way."),
    ("MgSO4 + NH3 + Na2HPO4 -> MgNH4PO4 + Na2SO4", 'SOLID', 'EQ', "Best near pH 9", "Struvite. It takes three kinds of ions at once, and sewage has all of them."),
    ("5 CaCl2 + 3 H3PO4 + 10 NaOH -> Ca5(PO4)3OH + 10 NaCl + 9 H2O", 'SOLID', 'EQ', "Above pH 7", "The mineral of teeth. Acid dissolves it, which is how cavities start."),
    ("Cu(OH)2 + H2SO4 -> CuSO4 + 2 H2O", 'DISSOLVE', 'EQ', "Seconds", "Acid dissolves the pale jelly to a clear blue."),
    ("Fe(OH)3 + 3 HCl -> FeCl3 + 3 H2O", 'DISSOLVE', 'EQ', "Below pH 3", "How acid removes rust."),
    ("CaO + H2O -> Ca(OH)2", 'DISSOLVE', 'lime', "A minute", "Slaking lime. It gives off enough heat to boil water when there is little of it."),
    ("2 H2O2 -> 2 H2O + O2", 'DECAY', 'peroxide peroxide_mno2 peroxide_yeast peroxide_iodide', "Months. Seconds to minutes with manganese dioxide, yeast or iodide",
     "Peroxide falls apart into water and oxygen. A catalyst offers an easier way and is still there afterwards. It gets hot."),
    ("H2O2 + 2 KI + 2 HCl -> I2 + 2 KCl + 2 H2O", 'REDOX', 'iodine_clock', "Minutes, in acid", "The slow half of the iodine clock. Peroxide takes electrons from iodide, and brown iodine appears."),
    ("I2 + 2 Na2S2O3 -> 2 NaI + Na2S4O6", 'REDOX', 'iodine_thio', "At once", "Thiosulfate takes the iodine away as fast as it forms. When it is used up, starch suddenly turns blue. That is the clock."),
    ("NaClO + H2O2 -> NaCl + H2O + O2", 'REDOX', 'bleach_peroxide', "Seconds", "Each destroys the other, and oxygen fizzes out."),
    ("NaClO + 2 KI + 2 HCl -> I2 + NaCl + 2 KCl + H2O", 'REDOX', 'bleach_iodide', "At once", "Used to measure bleach: the iodine tells how much there was."),
    ("Cl2 + 2 KI -> I2 + 2 KCl", 'REDOX', 'chlorine_iodide', "At once", "Chlorine pulls at electrons harder than iodine does."),
    ("Cl2 + H2O -> HClO + HCl", 'REDOX', 'chlorine_water', "At once, more of it above pH 3", "The hypochlorous acid is what kills germs in pools and tap water."),
    ("2 FeCl3 + 2 KI -> 2 FeCl2 + I2 + 2 KCl", 'REDOX', 'iron_iodide', "Seconds, in acid", "Iron(III) takes an electron from iodide."),
    ("4 FeSO4 + O2 + 8 NaOH + 2 H2O -> 4 Fe(OH)3 + 4 Na2SO4", 'REDOX', 'iron_air', "Minutes at pH 7, years at pH 3", "Air turns green iron(II) into brown rust flakes. Each step up in pH makes it 100 times faster."),
    ("2 FeSO4 + H2O2 + H2SO4 -> Fe2(SO4)3 + 2 H2O", 'REDOX', 'fenton', "Seconds", "Pale green turns yellow. Waste water plants use it."),
    ("2 KMnO4 + 10 FeSO4 + 8 H2SO4 -> 2 MnSO4 + 5 Fe2(SO4)3 + K2SO4 + 8 H2O", 'REDOX', 'permanganate_iron', "At once, in acid", "Every drop of purple vanishes until the iron(II) is used up. The first pink that stays marks the end."),
    ("2 KMnO4 + 5 H2O2 + 3 H2SO4 -> 2 MnSO4 + 5 O2 + K2SO4 + 8 H2O", 'REDOX', 'permanganate_peroxide', "Seconds, in acid", "The purple goes and oxygen fizzes. Here peroxide gives the electrons."),
    ("2 KMnO4 + 10 KI + 8 H2SO4 -> 2 MnSO4 + 5 I2 + 6 K2SO4 + 8 H2O", 'REDOX', 'permanganate_iodide', "At once, in acid", "Purple turns to brown iodine."),
    ("Mg + 2 HCl -> MgCl2 + H2", 'GAS', 'mg_acid', "Seconds", "Magnesium gives its electrons to H+, and hydrogen fizzes out. It gets hot."),
    ("Zn + 2 HCl -> ZnCl2 + H2", 'GAS', 'zn_acid', "Minutes", "The classic way to make hydrogen in class."), ("Zn + H2SO4 -> ZnSO4 + H2", 'GAS', 'zn_acid', "Minutes", "Zinc in battery acid."),
    ("Fe + 2 HCl -> FeCl2 + H2", 'GAS', 'fe_acid', "Many minutes", "Iron dissolves more slowly than zinc, because it holds its electrons tighter."),
    ("2 Al + 6 HCl -> 2 AlCl3 + 3 H2", 'GAS', 'al_acid', "Slow at first", "The oxide skin has to go first."),
    ("2 Al + 2 NaOH + 6 H2O -> 2 NaAl(OH)4 + 3 H2", 'GAS', 'al_lye', "Minutes, in strong lye", "How drain cleaner with aluminum bits works. Hot, with much hydrogen."),
    ("Zn + CuSO4 -> ZnSO4 + Cu", 'METAL', 'zn_cu', "Minutes", "Zinc gives its electrons to copper ions. Red copper grows on it, and the blue fades. Keep the two apart with a wire between, and you have a battery."),
    ("Fe + CuSO4 -> FeSO4 + Cu", 'METAL', 'fe_cu', "Minutes", "An iron nail gets a copper coat."), ("Mg + CuSO4 -> MgSO4 + Cu", 'METAL', 'mg_cu', "Seconds", "Magnesium is even keener to give electrons than zinc."),
    ("Cu + 2 AgNO3 -> Cu(NO3)2 + 2 Ag", 'METAL', 'cu_ag', "Minutes", "Silver crystals grow on a copper wire while the water turns blue."),
    ("Zn + 2 AgNO3 -> Zn(NO3)2 + 2 Ag", 'METAL', 'zn_ag', "Seconds", "Zinc pushes silver out of its solution."),
    ("Fe + 2 AgNO3 -> Fe(NO3)2 + 2 Ag", 'METAL', 'fe_ag', "Minutes", "Iron pushes silver out of its solution."),
    ("Zn + FeSO4 -> ZnSO4 + Fe", 'METAL', 'zn_fe', "Slow", "Why zinc protects steel: it gives its electrons first."), ("Mg + ZnSO4 -> MgSO4 + Zn", 'METAL', 'mg_zn', "Minutes", "Magnesium pushes zinc out."),
    ("Cu + 2 FeCl3 -> CuCl2 + 2 FeCl2", 'METAL', 'cu_fe3', "Minutes", "How circuit boards are etched. The iron(III) takes the electrons of the copper."),
    ("Fe + 2 FeCl3 -> 3 FeCl2", 'METAL', 'fe_fe3', "Minutes", "Two kinds of iron meet in the middle."),
    ("4 Fe + 3 O2 + 6 H2O -> 4 Fe(OH)3", 'METAL', 'rust', "Days, faster in salt water", "Rust. It takes water and oxygen together. Salt speeds it up, because electrons and ions travel more easily."),
    ("C6H12O6 -> 2 C2H5OH + 2 CO2", 'LIFE', 'ferment', "Hours, with yeast", "Fermentation. The CO2 raises dough, the alcohol stays in beer. Above 42 C the yeast dies."),
    ("CH4N2O + H2O -> 2 NH3 + CO2", 'LIFE', 'urease', "Minutes, with urease", "Soil life turns urea into ammonia, which raises the pH."),
    ("2 H2O -> 2 H2 + O2", 'CELL', 'CELL', "Above 1.23 V, about 1.8 V in practice", "Current pulls water apart: hydrogen at the cathode, twice as much as oxygen at the anode. Add a salt, acid or lye, or hardly any current flows."),
    ("2 NaCl + 2 H2O -> 2 NaOH + H2 + Cl2", 'CELL', 'CELL', "Above about 2.2 V, in strong brine", "Industry makes lye and chlorine this way. The water at the cathode turns basic."),
    ("2 CuSO4 + 2 H2O -> 2 Cu + O2 + 2 H2SO4", 'CELL', 'CELL', "Above about 1.5 V", "Copper plates the cathode. With a copper anode, that dissolves instead, and the blue stays."),
    ("2 KI + 2 H2O -> I2 + H2 + 2 KOH", 'CELL', 'CELL', "Above about 1.4 V", "Brown iodine streams from the anode."),
]


CYCLES = {row[1]: row[0] for row in nature.REACTIONS}       # {equation: the part of nature that it belongs to}
REACTIONS = [r for r in REACTIONS if r[0] not in CYCLES] + [row[1:] for row in nature.REACTIONS]


def members():
    """{ion or molecule: its family}."""
    return {row[0]: name for name, rows in FAMILIES.items() for row in rows}


def bare(formula):
    """(atoms, charge) of an ion such as SO42- or Cu(OH)42-: the last digit before the sign is its charge, if it is one."""
    if formula[-1] not in '+-':
        return chemistry.atoms(formula) or {}, 0
    found = next(row for rows in FAMILIES.values() for row in rows if row[0] == formula) if formula not in {'H+', 'OH-'} else (0, 1 if formula == 'H+' else -1)
    size, body = abs(found[1]), formula[:-1]
    return chemistry.atoms(body[:-1] if size > 1 else body) or {}, found[1]


def color(name):
    """The color to paint a substance with on its own, in linear light."""
    import math
    if name in SOLID_COLOR:
        return SOLID_COLOR[name]
    if name in INDICATORS:
        return tuple(math.exp(-x) for x in INDICATORS[name][-1][1])
    what = CHEMICALS[name][1] if name in CHEMICALS else {name: 1}
    if len(what) == 1 and next(iter(what)) in SOLID_COLOR:
        return SOLID_COLOR[next(iter(what))]
    takes = [sum(TAKES.get(k, (0, 0, 0))[c] for k in what) for c in range(3)]
    most = max(takes)
    return tuple(math.exp(-2.6 * x / most) for x in takes) if most else (0.62, 0.8, 0.92) if CHEMICALS.get(name, ('', '', L))[2] != S else WHITE


def pretty(formula):
    """A formula with small numbers, such as CO3 2- as people write it."""
    low, high = str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉'), str.maketrans('0123456789+-', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻')
    if formula in ONES or formula in {'H+', 'OH-'}:
        size = abs(ONES.get(formula, 1))
        body, sign = formula[:-1], formula[-1]
        if formula[-1] in '+-':
            return (body[:-1] if size > 1 else body).translate(low) + (str(size) if size > 1 else '').translate(high) + sign.translate(high)
    return formula.replace('(H2O)', '·').translate(low) if '(H2O)' not in formula else \
        formula.partition('(H2O)')[0].translate(low) + '·' + formula.partition('(H2O)')[2] + 'H₂O'


ONES = {row[0]: row[1] for rows in FAMILIES.values() for row in rows}


def title(name):
    """A family, solid or chemical as people write it."""
    return {'Carbonate': "Carbonate", 'Phosphate': "Phosphate"}.get(name) or (pretty(name) if name in ONES or name in CHEMICALS or name in SOLIDS else name)
