# SPDX-License-Identifier: GPL-3.0-or-later
"""The part of the chemistry library that nature runs by itself: water, soil, rock and the small life in them. No bpy.

The same tables as in matter.py, which takes them in. Sources as there, and [A] the data of the Aquaponics extension, which lists its own:
speeds of nitrifying and other bacteria from waste water models. The bacteria count in dry grams, and stay as many as they are here.
"""
KJ = 4.184
DAY = 86400.0

FAMILIES = {
    'Nitrite': [('HNO2', 0, 0, 0, 0), ('NO2-', -1, 1, -3.25, 14.6)],
    'Sulfide': [('H2S', 0, 0, 0, 0), ('HS-', -1, 1, -6.994, 5.3 * KJ)],
    'Sulfite': [('H2SO3', 0, 0, 0, 0), ('HSO3-', -1, 1, -1.85, -17.4), ('SO32-', -2, 2, -9.05, -26.7)],
    'Silicate': [('H4SiO4', 0, 0, 0, 0), ('H3SiO4-', -1, 1, -9.83, 6.12 * KJ)],
    'Lactate': [('C3H6O3', 0, 0, 0, 0), ('C3H5O3-', -1, 1, -3.86, -0.3)],
    **{name: [(name, 0, 0, 0, 0)] for name in ('N2', 'CH4', 'NH2Cl')},
}
HEAT = {'Nitrite': -119.2, 'Sulfide': -39.7, 'Sulfite': -608.8, 'Silicate': -1460.0, 'Lactate': -686.3, 'N2': -10.5, 'CH4': -89.0, 'NH2Cl': 66.9}
SOLIDS = {
    'FeS': ({'Fe2+': 1, 'HS-': 1}, 1, -3.915, 0.0), 'CaMg(CO3)2': ({'Ca2+': 1, 'Mg2+': 1, 'CO32-': 2}, 0, -17.09, -9.436 * KJ),
    **{name: ({}, 0, None, heat) for name, heat in
       {'FeS2': -178.2, 'S': 0.0, 'C6H10O5': -963.0, 'NaAlSi3O8': -3935.1, 'Al2Si2O5(OH)4': -4119.6, 'SiO2': -910.7}.items()},
}
SPEED, SLOW = {'CaMg(CO3)2': 60.0, 'FeS': 2.0}, {'CaMg(CO3)2': 6.0}
DENSE = {'FeS2': 5.0, 'S': 2.07, 'C6H10O5': 1.5, 'NaAlSi3O8': 2.62, 'SiO2': 2.65}
SOLID_COLOR = {'FeS': (0.012, 0.012, 0.014), 'FeS2': (0.55, 0.42, 0.14), 'S': (0.9, 0.75, 0.05), 'C6H10O5': (0.24, 0.12, 0.04), 'NaAlSi3O8': (0.7, 0.62, 0.55),
               'Al2Si2O5(OH)4': (0.7, 0.42, 0.25), 'SiO2': (0.75, 0.6, 0.38), 'CaMg(CO3)2': (0.75, 0.7, 0.62)}
GASES = {'N2': ('N2', 'N2', 6.4e-4, 1300), 'CH4': ('CH4', 'CH4', 1.4e-3, 1600), 'H2S': ('Sulfide', 'H2S', 1.0e-1, 2100), 'SO2': ('Sulfite', 'H2SO3', 1.2, 2900)}
AIR = {'N2': 0.7808}
CONDUCT = {'NO2-': 71.8, 'HS-': 65.0, 'HSO3-': 58.0, 'SO32-': 144.0, 'H3SiO4-': 30.0, 'C3H5O3-': 38.8}
TAKES = {'Algae': (14.0, 3.5, 16.0), 'Cyanobacteria': (9.0, 3.0, 8.0), 'Microbes': (2.0, 2.6, 4.0), 'Nitrifiers': (1.5, 2.6, 4.0), 'Cultures': (0.8, 0.9, 1.2)}
LOOSE = ('Nitrifiers', 'Microbes', 'Algae', 'Cyanobacteria', 'Cultures')

S, L, A, G = 'Solid', 'Liquid', 'In water', 'Gas'
CHEMICALS = (
    ('N2', "Nitrogen", "N2", G, 0.0, "Four fifths of the air. Most life can't use it until some bacteria turn it into ammonia."),
    ('CH4', "Methane", "CH4", G, -74.6, "Swamp gas and natural gas. Forms where things rot without oxygen. Burns, and warms the climate."),
    ('H2S', "Hydrogen sulfide", "Sulfide", G, -20.6, "Smells of rotten eggs. Forms in black mud without oxygen. Toxic to fish even at a trace, and to people."),
    ('SO2', "Sulfur dioxide", "Sulfite", G, -296.8, "A sharp gas from volcanoes and from burning coal. Turns into acid rain."),
    ('NaNO2', "Sodium nitrite", "Na+ Nitrite", S, -358.7, "Gives nitrite, the step between ammonia and nitrate. Toxic to fish."),
    ('HNO2', "Nitrous acid", "Nitrite", A, None, "The acid of nitrite. Below pH 5 more of it is there, above that nearly all is nitrite."),
    ('NH2Cl', "Chloramine", "NH2Cl", A, None, "Many waterworks use it at a few mg/L because it lasts longer than chlorine. Harms fish. More of it is toxic gas, which is why bleach and ammonia must never meet."),
    ('Na2SO3', "Sodium sulfite", "2*Na+ Sulfite", S, -1100.8, "Takes up oxygen, so it keeps wine, dried fruit and boiler water from oxidizing."),
    ('K2CO3', "Potassium carbonate", "2*K+ Carbonate", S, -1151.0, "Potash, the base in wood ash. Makes garden soil less sour."),
    ('KHCO3', "Potassium bicarbonate", "K+ Carbonate", S, -963.2, "Raises pH gently and feeds plants with potassium."),
    ('Mg(HCO3)2', "Magnesium bicarbonate", "Mg2+ 2*Carbonate", A, None, "The other half of hard water, next to calcium."),
    ('CaMg(CO3)2', "Dolomite", "CaMg(CO3)2", S, None, "The rock of whole mountain ranges, and a garden lime. Fizzes slowly in acid."),
    ('H4SiO4', "Silicic acid", "Silicate", A, None, "Dissolved silica from weathered rock. Diatoms and grasses build with it."),
    ('SiO2', "Quartz sand", "SiO2", S, None, "Sand. Nothing here dissolves it within a human lifetime."),
    ('NaAlSi3O8', "Feldspar", "NaAlSi3O8", S, None, "The most common mineral of the crust. Rain and CO2 turn it into clay."),
    ('Al2Si2O5(OH)4', "Clay", "Al2Si2O5(OH)4", S, None, "Kaolinite, what is left of feldspar. Holds water and nutrients in soil."),
    ('FeS', "Iron sulfide", "FeS", S, None, "What makes the mud of ponds and shores black."),
    ('FeS2', "Pyrite", "FeS2", S, None, "Fool's gold. Harmless in the ground, but air and water turn it into acid mine water."),
    ('FePO4', "Iron phosphate", "FePO4(H2O)2", S, None, "Phosphate that iron has locked up. Plants can hardly get at it."),
    ('S', "Sulfur", "S", S, 0.0, "Yellow and odorless. Gardeners use it to make soil more acidic, with the help of soil bacteria."),
    ('C6H10O5', "Cellulose", "C6H10O5", S, None, "What wood, leaves and paper are made of. One link of a long chain of sugars."),
    ('C3H6O3', "Lactic acid", "Lactate", L, -674.5, "The acid of yogurt, sauerkraut and sour milk."),
    ('NaC3H5O3', "Sodium lactate", "Na+ Lactate", A, None, "The salt of lactic acid."),
    ('Nitrifiers', "Nitrifying bacteria", "Nitrifiers", S, None, "Live in filters and soil. Turn ammonia into nitrite and that into nitrate, with oxygen."),
    ('Microbes', "Decay bacteria", "Microbes", S, None, "The life of soil and mud that breaks down what died. With oxygen they breathe it. Without, they use nitrate, then sulfate, and at last make methane."),
    ('Algae', "Algae in light", "Algae", S, None, "Small green life. In light it turns CO2 into sugar and oxygen. The simulation takes it to be always light."),
    ('Cyanobacteria', "Cyanobacteria", "Cyanobacteria", S, None, "Can take nitrogen from the air and turn it into ammonia. In light, as with algae."),
    ('Cultures', "Milk and vinegar cultures", "Cultures", S, None, "Bacteria that make lactic acid from sugar, and vinegar from alcohol where there is air."),
)
ALSO = {'Swamp gas': 'CH4', 'Potash': 'K2CO3', 'Ammonium': 'NH3', 'Nitrite': 'NaNO2', 'Nitrate': 'NaNO3', 'Phosphate': 'KH2PO4', 'Sand': 'SiO2', 'Leaves': 'C6H10O5', 'Wood': 'C6H10O5'}

# Speeds: grams of what is eaten for each dry gram of bacteria and day [A], as moles for each 100 g and second.
# 'half': half as fast at so many mol/L. 'without': half as fast with so many mol/L of that around.
O = {'O2': 8e-6}
CLOCKED = (
    ('nitrify_1', "2*Ammonia 3*O2", "2*Nitrite", 5.13 * 100 / 14 / DAY / 2, 65, {'Ammonia': 1, 'O2': 1, 'Nitrifiers': 1}, {'hot': 42, 'above': 6.5, 'half': {'Ammonia': 7e-5, 'O2': 9e-6}}),
    ('nitrify_2', "2*Nitrite O2", "2*NO3-", 21.6 * 100 / 14 / DAY / 2, 55, {'Nitrite': 1, 'O2': 1, 'Nitrifiers': 1}, {'hot': 42, 'above': 6.5, 'half': {'Nitrite': 2.7e-5, 'O2': 3.4e-5}}),
    ('breathe', "C6H12O6 6*O2", "6*Carbonate", 3.73 * 100 / 72 / DAY, 50, {'C6H12O6': 1, 'O2': 1, 'Microbes': 1}, {'hot': 50, 'half': {'C6H12O6': 1e-4, 'O2': 8e-6}}),
    ('denitrify', "5*C6H12O6 24*NO3-", "30*Carbonate 12*N2", 2.98 * 100 / 72 / DAY / 5, 50, {'C6H12O6': 1, 'NO3-': 1, 'Microbes': 1},
     {'hot': 50, 'half': {'C6H12O6': 1e-4, 'NO3-': 3.6e-5}, 'without': {'O2': 6e-6}}),
    ('sulfate_eaters', "C6H12O6 3*Sulfate", "6*Carbonate 3*Sulfide", 0.4 * 100 / 72 / DAY, 50, {'C6H12O6': 1, 'Sulfate': 1, 'Microbes': 1},
     {'hot': 50, 'half': {'C6H12O6': 1e-4, 'Sulfate': 9e-5}, 'without': {'O2': 1.6e-6, 'NO3-': 3.6e-5}}),
    ('swamp', "C6H12O6", "3*Carbonate 3*CH4", 0.15 * 100 / 72 / DAY, 55, {'C6H12O6': 1, 'Microbes': 1},
     {'hot': 45, 'half': {'C6H12O6': 2e-4}, 'without': {'O2': 6e-7, 'NO3-': 1.4e-5, 'Sulfate': 9e-5}}),
    ('rot', "C6H10O5", "C6H12O6", 0.0223 * 100 / DAY, 50, {'C6H10O5': 1, 'Microbes': 1}, {'hot': 55}),
    ('methane_eaters', "CH4 2*O2", "Carbonate", 1e-4, 50, {'CH4': 1, 'O2': 1, 'Microbes': 1}, {'hot': 45, 'half': {'CH4': 1e-5, 'O2': 8e-6}}),
    ('anammox', "Ammonia Nitrite", "N2", 5e-6, 70, {'Ammonia': 1, 'Nitrite': 1, 'Microbes': 1}, {'hot': 42, 'half': {'Ammonia': 1e-5, 'Nitrite': 1e-5}, 'without': {'O2': 1e-6}}),
    ('sulfide_air', "Sulfide 2*O2", "Sulfate", 24 / DAY, 50, {'Sulfide': 1, 'O2': 1}, {'half': {'O2': 3.1e-5}}),
    ('sulfur_eaters', "2*S 3*O2", "2*Sulfate", 5e-5, 55, {'S': 1, 'O2': 1, 'Microbes': 1}, {'hot': 50, 'half': {'O2': 3e-5}}),
    ('sulfite_air', "2*Sulfite O2", "2*Sulfate", 0.5, 60, {'Sulfite': 1, 'O2': 1}, {}),
    ('sulfite_peroxide', "Sulfite H2O2", "Sulfate", 1e3, 30, {'Sulfite': 1, 'H2O2': 1}, {'below': 7.0}),
    ('pyrite', "2*FeS2 7*O2", "2*Fe2+ 4*Sulfate", 2e-7, 57, {'FeS2': 1, 'O2': 1}, {'half': {'O2': 1e-4}}),
    ('feldspar', "2*NaAlSi3O8", "2*Na+ Al2Si2O5(OH)4 4*Silicate", 1e-10, 60, {'NaAlSi3O8': 1}, {}),
    ('photosynthesis', "6*Carbonate", "C6H12O6 6*O2", 1.1 / DAY / 0.6, 45, {'Carbonate': 1, 'Algae': 1}, {'hot': 38, 'below': 9.8, 'steep': 4, 'half': {'Carbonate': 2.5e-5}, 'without': {'H+': 1e-4}}),
    ('fix_nitrogen', "2*N2", "4*Ammonia 3*O2", 0.02 * 100 / 28 / DAY, 60, {'N2': 1, 'Cyanobacteria': 1}, {'hot': 38, 'half': {'N2': 1e-4}, 'without': {'Ammonia': 7e-5}}),
    ('mn_air', "2*Mn2+ O2", "2*MnO2", 3e-3, 50, {'Mn2+': 1, 'O2': 1, 'Microbes': 1}, {'hot': 45, 'above': 6.5}),
    ('chloramine', "Ammonia Hypochlorite", "NH2Cl", 1e5, 30, {'Ammonia': 1, 'Hypochlorite': 1}, {'above': 6.0}),
    ('bleach_thio', "4*Hypochlorite S2O32-", "2*Sulfate 4*Cl-", 1e4, 30, {'Hypochlorite': 1, 'S2O32-': 1}, {'above': 5.0}),
    ('chloramine_thio', "4*NH2Cl S2O32-", "4*Ammonia 2*Sulfate 4*Cl-", 10.0, 40, {'NH2Cl': 1, 'S2O32-': 1}, {}),
    ('sour_milk', "C6H12O6", "2*Lactate", 6e-4, 60, {'C6H12O6': 1, 'Cultures': 1}, {'hot': 48, 'above': 4.4, 'steep': 4, 'half': {'C6H12O6': 1e-2}}),
    ('vinegar', "C2H5OH O2", "Acetate", 5e-3, 50, {'C2H5OH': 1, 'O2': 1, 'Cultures': 1}, {'hot': 40, 'half': {'C2H5OH': 1e-2, 'O2': 3e-5}}),
)
LATE = {'nitrify_1', 'nitrify_2', 'breathe', 'denitrify', 'sulfate_eaters', 'swamp', 'rot', 'methane_eaters', 'anammox', 'sulfide_air', 'sulfur_eaters', 'pyrite', 'photosynthesis',
        'fix_nitrogen', 'mn_air', 'sour_milk', 'vinegar', 'ferment', 'rust', 'urease', 'iron_air', 'sulfite_air'}        # those that take hours or more

N, C, U, P, R = "Nitrogen cycle", "Carbon cycle", "Sulfur cycle", "Phosphorus and metals", "Rock, rain and hard water"
REACTIONS = [
    (N, "2 N2 + 6 H2O -> 4 NH3 + 3 O2", 'LIFE', 'fix_nitrogen', "Days, in light, while there is no ammonia yet", "Cyanobacteria, and the bacteria in the roots of beans, open the very strong bond of nitrogen. All protein began this way. The oxygen comes from the water that light splits."),
    (N, "CH4N2O + H2O -> 2 NH3 + CO2", 'LIFE', 'urease', "Minutes to hours, with urease", "Soil life turns the urea of urine and fertilizer into ammonia, which raises the pH."),
    (N, "2 NH3 + 3 O2 -> 2 HNO2 + 2 H2O", 'LIFE', 'nitrify_1', "Hours to days, above pH 6.5, with oxygen", "The first bacteria of a filter live on ammonia. They leave nitrite, which still harms fish, and acid. That is why the pH of a tank sinks over time."),
    (N, "2 HNO2 + O2 -> 2 HNO3", 'LIFE', 'nitrify_2', "Hours to days, with oxygen", "Other bacteria turn nitrite into nitrate, which is mild for fish and food for plants. A new filter needs weeks until enough of them live there."),
    (N, "5 C6H12O6 + 24 KNO3 -> 24 KHCO3 + 6 CO2 + 12 N2 + 18 H2O", 'LIFE', 'denitrify', "Days, only without oxygen", "In mud, bacteria breathe nitrate in place of oxygen. The nitrogen goes back into the air, and the pH rises again."),
    (N, "NH3 + HNO2 -> N2 + 2 H2O", 'LIFE', 'anammox', "Weeks, only without oxygen", "A short cut back to nitrogen, found in sea mud. Sewage plants use it to save energy."),
    (N, "NH3 + NaClO -> NH2Cl + NaOH", 'REDOX', 'chloramine', "At once", "Waterworks do this with a trace of each. With cleaners from the cupboard it gives toxic gas, so never mix bleach and ammonia."),
    (N, "4 NH2Cl + Na2S2O3 + 5 H2O -> 4 NH4Cl + Na2SO4 + H2SO4", 'REDOX', 'chloramine_thio', "Seconds", "What water conditioner does before the fish go in. The ammonia that was in the chloramine is set free, so the filter has to deal with it."),
    (N, "4 NaClO + Na2S2O3 + H2O -> 4 NaCl + Na2SO4 + H2SO4", 'REDOX', 'bleach_thio', "At once", "The same drops take the chlorine out of tap water."),
    (C, "6 CO2 + 6 H2O -> C6H12O6 + 6 O2", 'LIFE', 'photosynthesis', "Hours, in light", "Light builds sugar from CO2 and water, and oxygen is left over. As the CO2 goes, the pH rises, so ponds are more basic in the afternoon."),
    (C, "C6H12O6 + 6 O2 -> 6 CO2 + 6 H2O", 'LIFE', 'breathe', "Hours, with oxygen", "Breathing, the way back. Bacteria, fish and we all do it. Too much food in a pond uses up its oxygen this way, and the fish suffocate."),
    (C, "C6H10O5 + H2O -> C6H12O6", 'LIFE', 'rot', "Weeks to months", "Decay begins with enzymes that cut the long chains of wood and leaves into sugar. That is the slow step, so a compost heap takes months."),
    (C, "C6H12O6 -> 3 CO2 + 3 CH4", 'LIFE', 'swamp', "Weeks, with no oxygen, nitrate or sulfate", "When nothing is left to breathe with, bacteria make swamp gas. Rice fields, landfills and cows do the same, and biogas plants use it."),
    (C, "CH4 + 2 O2 -> CO2 + 2 H2O", 'LIFE', 'methane_eaters', "Hours to days, with oxygen", "Bacteria at the top of the mud eat most of the methane before it reaches the air."),
    (C, "C6H12O6 -> 2 C3H6O3", 'LIFE', 'sour_milk', "Hours, stops near pH 4", "Milk turns into yogurt and cabbage into sauerkraut. The acid keeps other germs away, and in the end stops the bacteria too."),
    (C, "C2H5OH + O2 -> CH3COOH + H2O", 'LIFE', 'vinegar', "Days, with air", "Wine that is left open turns into vinegar."),
    (C, "Na2CO3 + CO2 + H2O -> 2 NaHCO3", 'DISSOLVE', 'EQ', "At once", "How the sea takes up CO2. It uses up carbonate, which shells and corals need, and the pH sinks a little."),
    (U, "C6H12O6 + 3 Na2SO4 -> 6 NaHCO3 + 3 H2S", 'LIFE', 'sulfate_eaters', "Weeks, without oxygen and nitrate", "In deep mud, bacteria breathe sulfate. The hydrogen sulfide smells of rotten eggs and is toxic to roots and fish."),
    (U, "FeSO4 + H2S + 2 NaHCO3 -> FeS + Na2SO4 + 2 H2O + 2 CO2", 'SOLID', 'EQ', "Seconds", "Iron catches the sulfide and turns the mud black. It keeps the water above from getting toxic."),
    (U, "H2S + 2 O2 -> H2SO4", 'REDOX', 'sulfide_air', "Hours, with oxygen", "Where air gets in, the smell goes away and sulfate comes back."),
    (U, "2 S + 3 O2 + 2 H2O -> 2 H2SO4", 'LIFE', 'sulfur_eaters', "Weeks to months, in soil", "Soil bacteria live on sulfur and leave acid. Gardeners use it for blueberries, which like sour soil."),
    (U, "2 FeS2 + 7 O2 + 2 H2O -> 2 FeSO4 + 2 H2SO4", 'REDOX', 'pyrite', "Months to years", "Mines bring pyrite to the air. It turns to acid and iron, and the streams below run orange."),
    (U, "2 SO2 + O2 + 2 H2O -> 2 H2SO4", 'REDOX', 'sulfite_air', "Minutes to days in droplets", "Acid rain. The gas comes from volcanoes, and came from coal until power plants learned to filter it."),
    (U, "CaCO3 + H2SO4 -> CaSO4 + H2O + CO2", 'GAS', 'EQ', "Seconds here, years on a statue", "What acid rain does to marble. The gypsum that forms crumbles off. Lakes on limestone stay healthy, because the stone takes up the acid."),
    (P, "Ca5(PO4)3OH + 10 HCl -> 5 CaCl2 + 3 H3PO4 + H2O", 'DISSOLVE', 'EQ', "Minutes", "Rock phosphate only feeds plants where the soil is sour. The same happens to teeth, which acid from sugar eats at."),
    (P, "FeCl3 + Na3PO4 -> FePO4 + 3 NaCl", 'SOLID', 'EQ', "Seconds", "Iron holds on to phosphate, so soil gives it to plants only slowly. Lakes and sewage plants are treated with iron to starve algae."),
    (P, "2 MnSO4 + O2 + 2 H2O -> 2 MnO2 + 2 H2SO4", 'LIFE', 'mn_air', "Days, above pH 6.5", "Bacteria turn dissolved manganese into black crusts, as in wells, pipes and nodules on the sea floor."),
    (R, "2 NaAlSi3O8 + 2 CO2 + 11 H2O -> Al2Si2O5(OH)4 + 2 NaHCO3 + 4 H4SiO4", 'DISSOLVE', 'feldspar', "Centuries", "Rain with CO2 eats at granite and leaves clay. This is where soil comes from, and over millions of years it takes CO2 out of the air."),
    (R, "CaMg(CO3)2 + 2 CO2 + 2 H2O -> Ca(HCO3)2 + Mg(HCO3)2", 'DISSOLVE', 'EQ', "Slow", "Hard water comes from this and from limestone. Both take up CO2 on the way through the soil."),
    (R, "Ca(HCO3)2 -> CaCO3 + H2O + CO2", 'SOLID', 'EQ', "Slow, faster when it is hot", "CO2 leaves, and stone comes back: stalactites in caves, and scale in every kettle."),
    (R, "Ca(HCO3)2 + Ca(OH)2 -> 2 CaCO3 + 2 H2O", 'SOLID', 'EQ', "Seconds to minutes", "Waterworks add a little lime to take lime out. It turns bicarbonate into carbonate, which settles with the calcium."),
    (R, "CaCO3 + 2 HNO3 -> Ca(NO3)2 + H2O + CO2", 'DISSOLVE', 'EQ', "Seconds", "Shells or lime in a filter take up the acid that nitrification makes. That is why aquaponics needs a bit of lime now and then."),
]
