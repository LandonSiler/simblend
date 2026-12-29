# SPDX-License-Identifier: GPL-3.0-or-later
"""The periodic table: facts on all 118 elements, and which chemicals of the library hold them. No bpy.

The numbers come from mendeleev 1.4.0 by Lukasz Mentel (MIT license), which takes them from the CRC Handbook of Chemistry and Physics
(density, melting and boiling points at 1 atm, electronegativity after Pauling, abundance) and from the IUPAC tables of atomic weights.
For elements without a stable form the weight is the one of their longest lived form. Estimated values are left out.
The sentences are by Claude.
"""
from collections import namedtuple

from . import chemistry, matter

Element = namedtuple('Element', "number symbol name weight kind column row melts boils dense pull crust sea shells active text")
# {kind: (name, color)}
KINDS = {
    'NONMETAL': ("Nonmetals", (0.10, 0.66, 0.86)), 'HALOGEN': ("Halogens", (0.13, 0.72, 0.62)), 'NOBLE': ("Noble gases", (0.55, 0.45, 0.95)),
    'ALKALI': ("Alkali metals", (0.96, 0.42, 0.45)), 'EARTH': ("Alkaline earth metals", (0.97, 0.60, 0.20)), 'TRANSITION': ("Transition metals", (0.30, 0.52, 0.93)),
    'METAL': ("Other metals", (0.40, 0.58, 0.72)), 'METALLOID': ("Metalloids", (0.45, 0.72, 0.28)), 'LANTHANIDE': ("Lanthanides", (0.90, 0.42, 0.78)),
    'ACTINIDE': ("Actinides", (0.76, 0.36, 0.62)),
}
# symbol, name, weight in g/mol, kind, column, row (8 and 9 are the two rows below the table), melts and boils in C, density in g/cm3 near 25 C,
# electronegativity, mg in a kg of the Earth's crust, mg in a liter of sea water, electrons in each shell, whether it always decays
_ROWS = [
    ('H', 'Hydrogen', 1.008, 'NONMETAL', 1, 1, -259.2, -252.9, 8.2e-05, 2.2, 1400, 108000, (1,), 0,
     "The lightest element and the most common one in the universe. Half of what an acid is about: it gives away H+."),
    ('He', 'Helium', 4.0026, 'NOBLE', 18, 1, None, -268.9, 0.000164, None, 0.008, 7e-06, (2,), 0,
     "A gas that reacts with nothing. It lifts balloons and cools the magnets of hospital scanners."),
    ('Li', 'Lithium', 6.94, 'ALKALI', 1, 2, 180.5, 1342, 0.534, 0.98, 20, 0.18, (2, 1), 0,
     "The lightest metal. Its ions move back and forth in rechargeable batteries."),
    ('Be', 'Beryllium', 9.01218, 'EARTH', 2, 2, 1287, 2468, 1.85, 1.57, 2.8, 5.6e-06, (2, 2), 0,
     "A light, stiff metal for space telescopes and X-ray windows. Its dust is toxic."),
    ('B', 'Boron', 10.81, 'METALLOID', 13, 2, 2077, 4000, 2.34, 2.04, 10, 4.44, (2, 3), 0,
     "Found as borax in dry lake beds. It makes glass withstand heat, and plants need a trace of it."),
    ('C', 'Carbon', 12.011, 'NONMETAL', 14, 2, None, 3825, 2.2, 2.55, 200, 28, (2, 4), 0,
     "The backbone of all life. Pure, it is soft graphite or hard diamond."),
    ('N', 'Nitrogen', 14.007, 'NONMETAL', 15, 2, -210, -195.8, 0.001145, 3.04, 19, 0.5, (2, 5), 0,
     "Four fifths of the air. Plants can only use it once microbes or lightning have turned it into ammonia or nitrate."),
    ('O', 'Oxygen', 15.999, 'NONMETAL', 16, 2, -218.8, -183, 0.001308, 3.44, 461000, 857000, (2, 6), 0,
     "One fifth of the air and most of the weight of water. Fish breathe what is dissolved, only a few milligrams in a liter."),
    ('F', 'Fluorine', 18.9984, 'HALOGEN', 17, 2, -219.7, -188.1, 0.001553, 3.98, 585, 1.3, (2, 7), 0,
     "The most reactive element. As fluoride it protects teeth."),
    ('Ne', 'Neon', 20.1797, 'NOBLE', 18, 2, -248.6, -246, 0.000825, None, 0.005, 0.00012, (2, 8), 0,
     "The orange-red glow of advertising signs. It forms no known stable compounds."),
    ('Na', 'Sodium', 22.9898, 'ALKALI', 1, 3, 97.79, 882.9, 0.97, 0.93, 23600, 10800, (2, 8, 1), 0,
     "A soft metal that reacts fiercely with water. As an ion it is half of table salt."),
    ('Mg', 'Magnesium', 24.305, 'EARTH', 2, 3, 650, 1090, 1.74, 1.31, 23300, 1290, (2, 8, 2), 0,
     "Burns with a white light. It sits in the middle of every chlorophyll molecule, so leaves are green because of it."),
    ('Al', 'Aluminum', 26.9815, 'METAL', 13, 3, 660.3, 2519, 2.7, 1.61, 82300, 0.002, (2, 8, 3), 0,
     "The most common metal in the ground. A thin skin of oxide keeps it from corroding."),
    ('Si', 'Silicon', 28.085, 'METALLOID', 14, 3, 1414, 3265, 2.33, 1.9, 282000, 2.2, (2, 8, 4), 0,
     "Sand, glass and quartz are its oxide. Very pure, it carries nearly all electronics and solar cells."),
    ('P', 'Phosphorus', 30.9738, 'NONMETAL', 15, 3, 44.15, 280.5, 1.823, 2.19, 1050, 0.06, (2, 8, 5), 0,
     "Part of DNA and of bones. In lakes it is often what limits how much algae can grow."),
    ('S', 'Sulfur', 32.06, 'NONMETAL', 16, 3, 95.2, 444.6, 2.07, 2.58, 350, 905, (2, 8, 6), 0,
     "A yellow solid from volcanoes. Without air, microbes turn its salts into hydrogen sulfide, which smells of rotten eggs."),
    ('Cl', 'Chlorine', 35.45, 'HALOGEN', 17, 3, -101.5, -34.04, 0.002898, 3.16, 145, 19400, (2, 8, 7), 0,
     "A toxic, yellow-green gas. As chloride it is harmless and fills the sea. It keeps tap water free of germs."),
    ('Ar', 'Argon', 39.948, 'NOBLE', 18, 3, -189.3, -185.8, 0.001633, None, 3.5, 0.45, (2, 8, 8), 0,
     "Almost one percent of the air. It shields hot metal when people weld."),
    ('K', 'Potassium', 39.0983, 'ALKALI', 1, 4, 63.5, 759, 0.89, 0.82, 20900, 399, (2, 8, 8, 1), 0,
     "A soft metal that catches fire on water. As an ion it runs nerves, and plants need plenty of it."),
    ('Ca', 'Calcium', 40.078, 'EARTH', 2, 4, 842, 1484, 1.54, 1, 41500, 412, (2, 8, 8, 2), 0,
     "Bones, shells and limestone are made with it. It makes water hard."),
    ('Sc', 'Scandium', 44.9559, 'TRANSITION', 3, 4, 1541, 2836, 2.99, 1.36, 22, 6e-07, (2, 8, 9, 2), 0,
     "Rare and light. A little of it makes aluminum much stronger."),
    ('Ti', 'Titanium', 47.867, 'TRANSITION', 4, 4, 1670, 3287, 4.506, 1.54, 5650, 0.001, (2, 8, 10, 2), 0,
     "As strong as steel at about half the weight, and the body accepts it. Its oxide is the white of paint."),
    ('V', 'Vanadium', 50.9415, 'TRANSITION', 5, 4, 1910, 3407, 6, 1.63, 120, 0.0025, (2, 8, 11, 2), 0,
     "Added to steel for tools and springs. It also stores energy in large flow batteries."),
    ('Cr', 'Chromium', 51.9961, 'TRANSITION', 6, 4, 1907, 2671, 7.15, 1.66, 102, 0.0003, (2, 8, 13, 1), 0,
     "The mirror finish on taps, and what keeps stainless steel stainless."),
    ('Mn', 'Manganese', 54.938, 'TRANSITION', 7, 4, 1246, 2061, 7.3, 1.55, 950, 0.0002, (2, 8, 13, 2), 0,
     "Makes steel tough. Its oxide sits in dry batteries and splits hydrogen peroxide."),
    ('Fe', 'Iron', 55.845, 'TRANSITION', 8, 4, 1538, 2861, 7.87, 1.83, 56300, 0.002, (2, 8, 14, 2), 0,
     "The most used metal. It rusts in wet air, carries oxygen in blood, and plants turn yellow without it."),
    ('Co', 'Cobalt', 58.9332, 'TRANSITION', 9, 4, 1495, 2927, 8.86, 1.88, 25, 2e-05, (2, 8, 15, 2), 0,
     "Known for its blue in glass and for the cathodes of batteries. Vitamin B12 is built around it."),
    ('Ni', 'Nickel', 58.6934, 'TRANSITION', 10, 4, 1455, 2913, 8.9, 1.91, 84, 0.00056, (2, 8, 16, 2), 0,
     "Used in stainless steel, coins and rechargeable batteries."),
    ('Cu', 'Copper', 63.546, 'TRANSITION', 11, 4, 1085, 2560, 8.96, 1.9, 60, 0.00025, (2, 8, 18, 1), 0,
     "The metal of wires and pipes. Its salts are blue, and even a little of it harms snails and algae."),
    ('Zn', 'Zinc', 65.38, 'TRANSITION', 12, 4, 419.5, 907, 7.134, 1.65, 70, 0.0049, (2, 8, 18, 2), 0,
     "Protects steel by corroding first, and is the negative terminal of common dry batteries."),
    ('Ga', 'Gallium', 69.723, 'METAL', 13, 4, 29.76, 2229, 5.91, 1.81, 19, 3e-05, (2, 8, 18, 3), 0,
     "Melts in the hand. With arsenic or nitrogen it makes LEDs and fast chips."),
    ('Ge', 'Germanium', 72.63, 'METALLOID', 14, 4, 938.3, 2833, 5.323, 2.01, 1.5, 5e-05, (2, 8, 18, 4), 0,
     "The first transistors were made of it. Now it is found in fiber optics and infrared lenses."),
    ('As', 'Arsenic', 74.9216, 'METALLOID', 15, 4, None, 616, 5.75, 2.18, 1.8, 0.0037, (2, 8, 18, 5), 0,
     "A known poison that also gets into some well water. Used in small amounts in chips."),
    ('Se', 'Selenium', 78.971, 'NONMETAL', 16, 4, 220.8, 685, 4.809, 2.55, 0.05, 0.0002, (2, 8, 18, 6), 0,
     "Needed in traces and toxic in more than that. It conducts better in light."),
    ('Br', 'Bromine', 79.904, 'HALOGEN', 17, 4, -7.2, 58.8, 3.103, 2.96, 2.4, 67.3, (2, 8, 18, 7), 0,
     "The only nonmetal that is liquid in a room. It is taken from the brine of salt lakes."),
    ('Kr', 'Krypton', 83.798, 'NOBLE', 18, 4, -157.4, -153.4, 0.003425, None, 0.0001, 0.00021, (2, 8, 18, 8), 0,
     "A rare gas for special lamps and for the filling between window panes."),
    ('Rb', 'Rubidium', 85.4678, 'ALKALI', 1, 5, 39.3, 688, 1.53, 0.82, 90, 0.12, (2, 8, 18, 8, 1), 0,
     "Reacts even harder with water than potassium. It keeps time in small atomic clocks."),
    ('Sr', 'Strontium', 87.62, 'EARTH', 2, 5, 777, 1377, 2.64, 0.95, 370, 7.9, (2, 8, 18, 8, 2), 0,
     "Gives fireworks their red. Corals build a little of it into their skeletons."),
    ('Y', 'Yttrium', 88.9058, 'TRANSITION', 3, 5, 1522, 3345, 4.47, 1.22, 33, 1.3e-05, (2, 8, 18, 9, 2), 0,
     "Part of white LEDs, lasers and superconductors."),
    ('Zr', 'Zirconium', 91.224, 'TRANSITION', 4, 5, 1854, 4406, 6.52, 1.33, 165, 3e-05, (2, 8, 18, 10, 2), 0,
     "Withstands heat and corrosion, so it wraps the fuel in nuclear reactors."),
    ('Nb', 'Niobium', 92.9064, 'TRANSITION', 5, 5, 2477, 4741, 8.57, 1.6, 20, 1e-05, (2, 8, 18, 12, 1), 0,
     "Makes steel stronger, and as an alloy it makes the superconducting magnets of scanners."),
    ('Mo', 'Molybdenum', 95.95, 'TRANSITION', 6, 5, 2622, 4639, 10.2, 2.16, 1.2, 0.01, (2, 8, 18, 13, 1), 0,
     "Hardens steel. Microbes need it to take nitrogen out of the air."),
    ('Tc', 'Technetium', 97.9072, 'TRANSITION', 7, 5, 2157, 4262, 11, 2.1, None, None, (2, 8, 18, 13, 2), 1,
     "The lightest element with no stable form. Hospitals use it to look inside the body."),
    ('Ru', 'Ruthenium', 101.07, 'TRANSITION', 8, 5, 2333, 4147, 12.1, 2.2, 0.001, 7e-07, (2, 8, 18, 15, 1), 0,
     "Hardens platinum and works in chips, hard disks and catalysts."),
    ('Rh', 'Rhodium', 102.906, 'TRANSITION', 9, 5, 1963, 3695, 12.4, 2.28, 0.001, None, (2, 8, 18, 16, 1), 0,
     "One of the rarest metals. It cleans nitrogen oxides out of car exhaust."),
    ('Pd', 'Palladium', 106.42, 'TRANSITION', 10, 5, 1555, 2963, 12, 2.2, 0.015, None, (2, 8, 18, 18), 0,
     "Soaks up hydrogen like a sponge. It works in catalytic converters."),
    ('Ag', 'Silver', 107.868, 'TRANSITION', 11, 5, 961.8, 2162, 10.5, 1.93, 0.075, 4e-05, (2, 8, 18, 18, 1), 0,
     "Conducts electricity better than any other metal. Its chloride is a white solid that darkens in light."),
    ('Cd', 'Cadmium', 112.414, 'TRANSITION', 12, 5, 321.1, 767, 8.69, 1.69, 0.15, 0.00011, (2, 8, 18, 18, 2), 0,
     "A toxic metal from older rechargeable batteries and yellow paint."),
    ('In', 'Indium', 114.818, 'METAL', 13, 5, 156.6, 2027, 7.31, 1.78, 0.25, 0.02, (2, 8, 18, 18, 3), 0,
     "Its oxide with tin conducts and is clear, which is how touch screens work."),
    ('Sn', 'Tin', 118.71, 'METAL', 14, 5, 231.9, 2586, 7.287, 1.96, 2.3, 4e-06, (2, 8, 18, 18, 4), 0,
     "Coats food cans, makes bronze with copper, and is most of modern solder."),
    ('Sb', 'Antimony', 121.76, 'METALLOID', 15, 5, 630.6, 1587, 6.68, 2.05, 0.2, 0.00024, (2, 8, 18, 18, 5), 0,
     "Makes plastics burn less easily and hardens lead in car batteries."),
    ('Te', 'Tellurium', 127.6, 'METALLOID', 16, 5, 449.5, 988, 6.232, 2.1, 0.001, None, (2, 8, 18, 18, 6), 0,
     "A rare element used in some solar panels and coolers without moving parts."),
    ('I', 'Iodine', 126.904, 'HALOGEN', 17, 5, 113.7, 184.4, 4.933, 2.66, 0.45, 0.06, (2, 8, 18, 18, 7), 0,
     "A violet-black solid that turns starch deep blue. The thyroid needs it."),
    ('Xe', 'Xenon', 131.293, 'NOBLE', 18, 5, -111.8, -108.1, 0.005366, 2.6, 3e-05, 5e-05, (2, 8, 18, 18, 8), 0,
     "A heavy gas for bright lamps, and the fuel of ion engines in space."),
    ('Cs', 'Cesium', 132.905, 'ALKALI', 1, 6, 28.5, 671, 1.873, 0.79, 3, 0.0003, (2, 8, 18, 18, 8, 1), 0,
     "Melts on a warm day. The second is defined by the light that its atoms take up."),
    ('Ba', 'Barium', 137.327, 'EARTH', 2, 6, 727, 1845, 3.62, 0.89, 425, 0.013, (2, 8, 18, 18, 8, 2), 0,
     "Its sulfate is so hard to dissolve that patients can safely drink it for X-ray pictures."),
    ('La', 'Lanthanum', 138.905, 'LANTHANIDE', 3, 8, 920, 3464, 6.15, 1.1, 39, 3.4e-06, (2, 8, 18, 18, 9, 2), 0,
     "Used in camera lenses and in the batteries of hybrid cars. The first of the rare earths."),
    ('Ce', 'Cerium', 140.116, 'LANTHANIDE', 4, 8, 799, 3443, 6.77, 1.12, 66.5, 1.2e-06, (2, 8, 18, 19, 9, 2), 0,
     "The sparks of a lighter come from it. The most common of the rare earths."),
    ('Pr', 'Praseodymium', 140.908, 'LANTHANIDE', 5, 8, 931, 3520, 6.773, 1.13, 9.2, 6.4e-07, (2, 8, 18, 21, 8, 2), 0,
     "Colors glass yellow-green and makes strong magnets with neodymium."),
    ('Nd', 'Neodymium', 144.242, 'LANTHANIDE', 6, 8, 1016, 3074, 7.01, 1.14, 41.5, 2.8e-06, (2, 8, 18, 22, 8, 2), 0,
     "The strongest common magnets hold it, from headphones to wind turbines."),
    ('Pm', 'Promethium', 144.913, 'LANTHANIDE', 7, 8, 1042, None, 7.26, None, None, None, (2, 8, 18, 23, 8, 2), 1,
     "Radioactive, with no stable form. Nearly all of it is made by people."),
    ('Sm', 'Samarium', 150.36, 'LANTHANIDE', 8, 8, 1072, 1794, 7.52, 1.17, 7.05, 4.5e-07, (2, 8, 18, 24, 8, 2), 0,
     "Its magnets with cobalt keep their strength in heat."),
    ('Eu', 'Europium', 151.964, 'LANTHANIDE', 9, 8, 822, 1529, 5.24, None, 2, 1.3e-07, (2, 8, 18, 25, 8, 2), 0,
     "The red and blue glow in lamps, screens and the hidden marks of euro notes."),
    ('Gd', 'Gadolinium', 157.25, 'LANTHANIDE', 10, 8, 1313, 3273, 7.9, 1.2, 6.2, 7e-07, (2, 8, 18, 25, 9, 2), 0,
     "Drawn to magnets near room temperature. It makes scans of the body clearer."),
    ('Tb', 'Terbium', 158.925, 'LANTHANIDE', 11, 8, 1359, 3230, 8.23, None, 1.2, 1.4e-07, (2, 8, 18, 27, 8, 2), 0,
     "Glows green in lamps and screens."),
    ('Dy', 'Dysprosium', 162.5, 'LANTHANIDE', 12, 8, 1412, 2567, 8.55, 1.22, 5.2, 9.1e-07, (2, 8, 18, 28, 8, 2), 0,
     "Keeps the magnets of electric motors strong when they get hot."),
    ('Ho', 'Holmium', 164.93, 'LANTHANIDE', 13, 8, 1472, 2700, 8.8, 1.23, 1.3, 2.2e-07, (2, 8, 18, 29, 8, 2), 0,
     "Has the strongest magnetism of any atom. Used in medical lasers."),
    ('Er', 'Erbium', 167.259, 'LANTHANIDE', 14, 8, 1529, 2868, 9.07, 1.24, 3.5, 8.7e-07, (2, 8, 18, 30, 8, 2), 0,
     "Boosts the light in the long fiber cables of the internet."),
    ('Tm', 'Thulium', 168.934, 'LANTHANIDE', 15, 8, 1545, 1950, 9.321, 1.25, 0.52, 1.7e-07, (2, 8, 18, 31, 8, 2), 0,
     "Rare, and used in small portable X-ray devices."),
    ('Yb', 'Ytterbium', 173.045, 'LANTHANIDE', 16, 8, 824, 1196, 6.9, None, 3.2, 8.2e-07, (2, 8, 18, 32, 8, 2), 0,
     "Found in strong lasers and in some of the most exact clocks ever built."),
    ('Lu', 'Lutetium', 174.967, 'LANTHANIDE', 17, 8, 1663, 3402, 9.84, 1, 0.8, 1.5e-07, (2, 8, 18, 32, 9, 2), 0,
     "The heaviest rare earth. It is used in detectors for medical scans."),
    ('Hf', 'Hafnium', 178.49, 'TRANSITION', 4, 6, 2233, 4600, 13.3, 1.3, 3, 7e-06, (2, 8, 18, 32, 10, 2), 0,
     "Insulates the tiny gates inside computer chips."),
    ('Ta', 'Tantalum', 180.948, 'TRANSITION', 5, 6, 3017, 5455, 16.4, 1.5, 2, 2e-06, (2, 8, 18, 32, 11, 2), 0,
     "Stores charge in the small capacitors of phones. The body accepts it as an implant."),
    ('W', 'Tungsten', 183.84, 'TRANSITION', 6, 6, 3414, 5555, 19.3, 1.7, 1.25, 0.0001, (2, 8, 18, 32, 12, 2), 0,
     "Has the highest melting point of all metals. It glowed in old light bulbs."),
    ('Re', 'Rhenium', 186.207, 'TRANSITION', 7, 6, 3185, 5590, 20.8, 1.9, 0.0007, 4e-06, (2, 8, 18, 32, 13, 2), 0,
     "Very rare. It keeps the blades of jet engines strong in heat."),
    ('Os', 'Osmium', 190.23, 'TRANSITION', 8, 6, 3033, 5008, 22.59, 2.2, 0.0015, None, (2, 8, 18, 32, 14, 2), 0,
     "The densest element that occurs in nature. Used in hard tips."),
    ('Ir', 'Iridium', 192.217, 'TRANSITION', 9, 6, 2446, 4428, 22.56, 2.2, 0.001, None, (2, 8, 18, 32, 15, 2), 0,
     "Hardly corrodes at all. A thin layer of it in the ground marks the impact of the asteroid that ended the dinosaurs."),
    ('Pt', 'Platinum', 195.084, 'TRANSITION', 10, 6, 1768, 3825, 21.5, 2.2, 0.005, None, (2, 8, 18, 32, 17, 1), 0,
     "Speeds up reactions without being used up, in car exhausts and fuel cells."),
    ('Au', 'Gold', 196.967, 'TRANSITION', 11, 6, 1064, 2836, 19.3, 2.4, 0.004, 4e-06, (2, 8, 18, 32, 18, 1), 0,
     "Does not rust. It coats the contacts of electronics."),
    ('Hg', 'Mercury', 200.592, 'TRANSITION', 12, 6, -38.83, 356.6, 13.53, 1.9, 0.085, 3e-05, (2, 8, 18, 32, 18, 2), 0,
     "The only metal that is liquid in a room. It is toxic and builds up in fish."),
    ('Tl', 'Thallium', 204.38, 'METAL', 13, 6, 304, 1473, 11.8, 1.8, 0.85, 1.9e-05, (2, 8, 18, 32, 18, 3), 0,
     "A strong poison. Used in small amounts in infrared optics."),
    ('Pb', 'Lead', 207.2, 'METAL', 14, 6, 327.5, 1749, 11.3, 1.8, 14, 3e-05, (2, 8, 18, 32, 18, 4), 0,
     "A heavy, soft and toxic metal. It stores energy in car batteries."),
    ('Bi', 'Bismuth', 208.98, 'METAL', 15, 6, 271.4, 1564, 9.79, 1.9, 0.0085, 2e-05, (2, 8, 18, 32, 18, 5), 0,
     "A heavy metal with low toxicity. It forms stepped crystals in rainbow colors."),
    ('Po', 'Polonium', 209, 'METALLOID', 16, 6, 254, 962, 9.2, 2, 2e-10, 1.5e-14, (2, 8, 18, 32, 18, 6), 1,
     "Strongly radioactive and very toxic. Found by Marie and Pierre Curie."),
    ('At', 'Astatine', 210, 'HALOGEN', 17, 6, 302, None, None, 2.2, None, None, (2, 8, 18, 32, 18, 7), 1,
     "The rarest element in the crust. It decays within hours."),
    ('Rn', 'Radon', 222, 'NOBLE', 18, 6, -71, -61.7, 0.009074, None, 4e-13, 6e-16, (2, 8, 18, 32, 18, 8), 1,
     "A radioactive gas that seeps out of rock and can collect in cellars."),
    ('Fr', 'Francium', 223, 'ALKALI', 1, 7, 21, None, None, 0.7, None, None, (2, 8, 18, 32, 18, 8, 1), 1,
     "Only traces exist at any time, since it decays within minutes."),
    ('Ra', 'Radium', 226, 'EARTH', 2, 7, 696, None, 5, 0.9, 9e-07, 8.9e-11, (2, 8, 18, 32, 18, 8, 2), 1,
     "Once painted on watch hands to make them glow. It is strongly radioactive."),
    ('Ac', 'Actinium', 227, 'ACTINIDE', 3, 9, 1050, 3200, 10, 1.1, 5.5e-10, None, (2, 8, 18, 32, 18, 9, 2), 1,
     "So radioactive that it glows blue in the dark. It is studied against cancer."),
    ('Th', 'Thorium', 232.038, 'ACTINIDE', 4, 9, 1750, 4785, 11.7, 1.3, 9.6, 1e-06, (2, 8, 18, 32, 18, 10, 2), 1,
     "Weakly radioactive and more common than uranium. It could serve as nuclear fuel."),
    ('Pa', 'Protactinium', 231.036, 'ACTINIDE', 5, 9, 1572, None, 15.4, 1.5, 1.4e-06, 5e-11, (2, 8, 18, 32, 20, 9, 2), 1,
     "A rare step in the decay of uranium, with almost no use."),
    ('U', 'Uranium', 238.029, 'ACTINIDE', 6, 9, 1135, 4131, 19.1, 1.7, 2.7, 0.0032, (2, 8, 18, 32, 21, 9, 2), 1,
     "The heavy metal that fuels nuclear power stations."),
    ('Np', 'Neptunium', 237, 'ACTINIDE', 7, 9, 644, None, 20.2, 1.3, None, None, (2, 8, 18, 32, 22, 9, 2), 1,
     "Made from uranium in reactors, and the first element beyond it."),
    ('Pu', 'Plutonium', 244, 'ACTINIDE', 8, 9, 640, 3228, 19.7, 1.3, None, None, (2, 8, 18, 32, 24, 8, 2), 1,
     "Made in reactors. Its heat powers probes far from the sun."),
    ('Am', 'Americium', 243, 'ACTINIDE', 9, 9, 1176, None, 12, None, None, None, (2, 8, 18, 32, 25, 8, 2), 1,
     "A tiny amount of it sits in many smoke detectors."),
    ('Cm', 'Curium', 247, 'ACTINIDE', 10, 9, 1345, None, 13.51, None, None, None, (2, 8, 18, 32, 25, 9, 2), 1,
     "Named after Marie and Pierre Curie. It powers instruments on Mars rovers."),
    ('Bk', 'Berkelium', 247, 'ACTINIDE', 11, 9, 986, None, 14.78, None, None, None, (2, 8, 18, 32, 27, 8, 2), 1,
     "Made in tiny amounts at Berkeley, mostly to make heavier elements."),
    ('Cf', 'Californium', 251, 'ACTINIDE', 12, 9, 900, None, 15.1, None, None, None, (2, 8, 18, 32, 28, 8, 2), 1,
     "Gives off neutrons, which help to start reactors and to look for oil."),
    ('Es', 'Einsteinium', 252, 'ACTINIDE', 13, 9, 860, None, None, None, None, None, (2, 8, 18, 32, 29, 8, 2), 1,
     "First found in the fallout of a test explosion. Only millionths of a gram are ever made."),
    ('Fm', 'Fermium', 257, 'ACTINIDE', 14, 9, 1527, None, None, None, None, None, (2, 8, 18, 32, 30, 8, 2), 1,
     "The heaviest element that can form inside a reactor."),
    ('Md', 'Mendelevium', 258, 'ACTINIDE', 15, 9, 827, None, None, None, None, None, (2, 8, 18, 32, 31, 8, 2), 1,
     "Made one atom at a time. Named after the maker of the periodic table."),
    ('No', 'Nobelium', 259, 'ACTINIDE', 16, 9, 827, None, None, None, None, None, (2, 8, 18, 32, 32, 8, 2), 1,
     "Named after Alfred Nobel. Known only from single atoms."),
    ('Lr', 'Lawrencium', 262, 'ACTINIDE', 17, 9, 1627, None, None, None, None, None, (2, 8, 18, 32, 32, 8, 3), 1,
     "Named after the inventor of the cyclotron. Known only from single atoms."),
    ('Rf', 'Rutherfordium', 267, 'TRANSITION', 4, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 10, 2), 1,
     "Made in accelerators. Its best known forms last from seconds to hours."),
    ('Db', 'Dubnium', 268, 'TRANSITION', 5, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 11, 2), 1,
     "Named after the research town of Dubna. Made one atom at a time."),
    ('Sg', 'Seaborgium', 271, 'TRANSITION', 6, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 12, 2), 1,
     "Named after Glenn Seaborg while he was alive. It lasts minutes at most."),
    ('Bh', 'Bohrium', 274, 'TRANSITION', 7, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 13, 2), 1,
     "Named after Niels Bohr. It lasts minutes at most."),
    ('Hs', 'Hassium', 269, 'TRANSITION', 8, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 14, 2), 1,
     "Named after the German state of Hesse. It lasts seconds."),
    ('Mt', 'Meitnerium', 276, 'TRANSITION', 9, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 15, 2), 1,
     "Named after Lise Meitner, who helped to explain nuclear fission."),
    ('Ds', 'Darmstadtium', 281, 'TRANSITION', 10, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 17, 1), 1,
     "Named after the city of Darmstadt, where it was first made."),
    ('Rg', 'Roentgenium', 281, 'TRANSITION', 11, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 1), 1,
     "Named after the discoverer of X-rays. It should behave like gold."),
    ('Cn', 'Copernicium', 285, 'TRANSITION', 12, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 2), 1,
     "Named after Copernicus. It seems to be as volatile as mercury."),
    ('Nh', 'Nihonium', 286, 'METAL', 13, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 3), 1,
     "The first element found in Japan. Named after the country."),
    ('Fl', 'Flerovium', 289, 'METAL', 14, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 4), 1,
     "Named after a laboratory in Dubna. It lasts about two seconds."),
    ('Mc', 'Moscovium', 288, 'METAL', 15, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 5), 1,
     "Named after the region of Moscow. It lasts less than a second."),
    ('Lv', 'Livermorium', 293, 'METAL', 16, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 6), 1,
     "Named after Livermore in California. It lasts a fraction of a second."),
    ('Ts', 'Tennessine', 294, 'HALOGEN', 17, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 7), 1,
     "Named after Tennessee. It stands below iodine and astatine."),
    ('Og', 'Oganesson', 294, 'NOBLE', 18, 7, None, None, None, None, None, None, (2, 8, 18, 32, 32, 18, 8), 1,
     "The heaviest element known. Only a handful of atoms were ever made."),
]
TABLE = [Element(k + 1, *row) for k, row in enumerate(_ROWS)]
FIND = {e.symbol: e for e in TABLE}
_made = {}


def find(text):
    """An element by its symbol, name or number, or None."""
    text = str(text).strip()
    if text.isdigit():
        return TABLE[int(text) - 1] if 0 < int(text) <= len(TABLE) else None
    return FIND.get(text) or next((e for e in TABLE if text.lower() in (e.name.lower(), e.symbol.lower())), None)


def inside(chemical):
    """[(element, how many atoms)] of a chemical of the library, or nothing for living things and mixtures."""
    if 'inside' not in _made:
        _made['inside'] = {key: [(FIND[s], n) for s, n in (chemistry.atoms(key) or {}).items()] for key in (*matter.CHEMICALS, 'H2O') if key not in matter.LOOSE}
    return _made['inside'].get(chemical, [])


def holding(symbol):
    """The chemicals of the library that hold an element, simple ones first."""
    if 'holding' not in _made:
        rows = {}
        inside('')
        for key, parts in _made['inside'].items():
            for element, _n in parts:
                rows.setdefault(element.symbol, []).append((len(parts), sum(n for _e, n in parts), key))
        _made['holding'] = {s: [key for *_n, key in sorted(r)] for s, r in rows.items()}
    return _made['holding'].get(symbol, [])


def state(element, celsius=25.0):
    """'solid', 'liquid', 'gas' or None if nobody knows."""
    if element.symbol == 'He':
        return 'gas'
    if element.boils is not None and celsius >= element.boils:
        return 'gas'
    if element.symbol in {'C', 'As'}:
        return 'solid'
    if element.melts is None:
        return None
    return 'liquid' if celsius >= element.melts else 'solid'


def weight(element):
    return f"[{element.weight:g}]" if element.active and element.number not in {90, 91, 92} else f"{element.weight:g}"


def _warm(c):
    return f"{c * 1.8 + 32:,.0f} F ({c:,.0f} C)".replace("-", "\u2212")


def _small(x, unit):
    return f"{x:,.0f} {unit}" if x >= 100 else f"{x:.2g} {unit}" if x >= 0.001 else f"{x * 1000:.1g} thousandths of a {unit}" if x >= 1e-5 else f"Less than a hundred thousandth of a {unit}"


def facts(element):
    """[(what, value)] for a panel."""
    e, now = element, state(element)
    rows = [("Atomic number", str(e.number)), ("Atomic weight", f"{weight(e)} g/mol"), ("Kind", KINDS[e.kind][0].rstrip("s") if e.kind != 'NOBLE' else "Noble gas"),
            ("At room temperature", now.capitalize() if now else "Not known")]
    if e.melts is not None:
        rows.append(("Melts at", _warm(e.melts)))
    if e.boils is not None:
        rows.append(("Turns to gas at" if e.symbol in {'C', 'As'} else "Boils at", _warm(e.boils)))
    if e.dense is not None:
        rows.append(("Density", f"{e.dense * 1000:.3g} g/L" if now == 'gas' else f"{e.dense:.3g} g/cm\u00b3"))
    if e.pull is not None:
        rows.append(("Electronegativity", f"{e.pull:g}"))
    rows.append(("Electrons in each shell", "  ".join(map(str, e.shells))))
    if e.crust:
        rows.append(("In the ground", _small(e.crust, "mg") + " per kg"))
    if e.sea:
        rows.append(("In the sea", _small(e.sea, "mg") + " per liter"))
    rows.append(("Radioactive", "Yes, it always decays" if e.active else "No, stable forms exist"))
    return rows
