# SPDX-License-Identifier: GPL-3.0-or-later
"""Theory materials: 3D printed plastics, for which no building code gives allowed values. No bpy. SI units.

All numbers here are measured and name their source. What nobody measured is None and not made up: it is then counted with something that is
known to be on the safe side, and the page says so. Each strength is a range, from the weakest to the strongest average that was found for
solid prints. The user's own tests replace a range as soon as there are three of them.
"""
import math

from . import masses

M, G = 1e6, 1e9
NAMES = {'PULL': "Pulled", 'BEND': "Bent", 'PUSH': "Pressed", 'STIFF': "Stiffness"}
ENOUGH = 5, 3               # strengths and stiffnesses until a plastic can go to the main list. ASTM D638 and D790 ask for five specimens


class Plastic:
    """ways: how it can be printed, [(name, what it means, {what: (low, high, number of the source) or None})]. lasts: (stress, sentence) of the
    study that held it for hours, if there is one. aside: what was measured but can't be counted here."""

    def __init__(self, name, about, color, density, nu, nu_note, soft, lasts, ways, sources, aside=""):
        self.name, self.about, self.color, self.density, self.nu, self.nu_note = name, about, color, density, nu, nu_note
        self.soft, self.lasts, self.ways, self.sources = soft, lasts, ways, sources
        self.aside = aside


ALONG, ACROSS = "Layers along It", "Layers across It"
_ALONG = "Printed lying down. The load runs along the layers"
_ACROSS = "Printed standing up. The load pulls one layer off the next, where prints are weakest"
PLASTICS = {
    'PLA': Plastic("PLA", "Printed from filament (FDM), solid inside", (0.36, 0.78, 0.66), 1240, 0.37, "0.36 to 0.38, measured (1)", (53, 55, 3),
                   (15 * M, "In one study printed PLA that was pulled with 15 MPa all the time broke after 1.2 to 2.3 hours (4)"), (
        (ALONG, _ALONG, {'PULL': (30.8 * M, 55.7 * M, "1, 2"), 'BEND': (42.5 * M, 87.0 * M, "2, 3"), 'PUSH': (26.9 * M, 43.8 * M, "1"), 'STIFF': (1.71 * G, 3.1 * G, "1, 2, 3")}),
        (ACROSS, _ACROSS, {'PULL': (11.5 * M, 22.8 * M, "2, 5"), 'BEND': (21.3 * M, 21.3 * M, "2"), 'PUSH': None, 'STIFF': (1.91 * G, 1.91 * G, "2")})), (
        ("Elastic asymmetry of PLA, Materials 13, 15", "https://www.mdpi.com/1996-1944/13/1/15"),
        ("PLA by print direction, PMC7215744", "https://pmc.ncbi.nlm.nih.gov/articles/PMC7215744/"),
        ("Prusament recycled PLA data sheet", "https://prusament.com/wp-content/uploads/2021/12/7_PLA-Recycled_Prusament_TDS_2021_V4.pdf"),
        ("Tensile creep of printed PLA, Polymers 12, 2962", "https://publications.aston.ac.uk/id/eprint/43316/1/polymers_12_02962_v2.pdf"),
        ("Strength between PLA layers, PMC9828590", "https://pmc.ncbi.nlm.nih.gov/articles/PMC9828590/"))),
    'PETG': Plastic("PETG", "Printed from filament (FDM), solid inside", (0.40, 0.66, 0.90), 1270, 0.38, "0.38, from the literature (1)", (68, 68, 3), None, (
        (ALONG, _ALONG, {'PULL': (35.1 * M, 50.0 * M, "2, 3"), 'BEND': (66.0 * M, 70.0 * M, "3"), 'PUSH': (69.4 * M, 69.4 * M, "1"), 'STIFF': (1.5 * G, 1.89 * G, "1, 3")}),
        (ACROSS, _ACROSS, {'PULL': (12.3 * M, 18.0 * M, "1, 3"), 'BEND': None, 'PUSH': (62.6 * M, 62.6 * M, "1"), 'STIFF': (1.41 * G, 1.41 * G, "1")})), (
        ("PETG pulled and pressed, Applied Sciences 16, 9401", "https://www.mdpi.com/2076-3417/16/19/9401"),
        ("Printed PETG, J. Manuf. Mater. Process. 10, 64", "https://www.mdpi.com/2504-4494/10/2/64"),
        ("Prusament PETG data sheet", "https://prusament.com/wp-content/uploads/2022/10/PETG_Prusament_TDS_2021_10_EN.pdf"))),
    'PLANT': Plastic("Plant-Based Resin", "Anycubic plant-based resin from a resin printer (LCD), cured", (0.72, 0.80, 0.42), 1095, 0.4,
                     "Not measured. Counted in the middle of the 0.3 to 0.5 that solid plastics have, which changes how far a bar bends by less than 1%", (60, 65, 1), None, (
        ("0.05 mm Layers", "Fine layers make the strongest prints. All print angles are in the range",
         {'PULL': (29.6 * M, 47.2 * M, "1"), 'BEND': None, 'PUSH': None, 'STIFF': (1.3 * G, 1.5 * G, "1, the maker's value")}),
        ("0.1 mm Layers", "All print angles are in the range", {'PULL': (16.1 * M, 27.8 * M, "1"), 'BEND': None, 'PUSH': None, 'STIFF': (1.3 * G, 1.5 * G, "1, the maker's value")}),
        ("0.2 mm Layers", "Thick layers make weak prints. All print angles are in the range",
         {'PULL': (9.1 * M, 25.6 * M, "1"), 'BEND': None, 'PUSH': None, 'STIFF': (1.3 * G, 1.5 * G, "1, the maker's value")})), (
        ("Plant-based resin in 27 print settings, Eng 7, 237", "https://www.mdpi.com/2673-4117/7/5/237"),
        ("Plant-based resin for dental models", "https://www.researchgate.net/publication/413853779_In_Vitro_Assessment_of_Plant-Based_3D-Printed_Resin_for_Dental_Model_Applications")),
                     "Another study bent this resin until 50 MPa and crushed it at 127 MPa (2). It is not tied to a layer height here, so it is not counted"),
}

# Student's t for 95 % in the middle, by degrees of freedom
_T = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
      2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def expect(values):
    """(low, high): where 95 % of the next prints lie, after three or more results. The prediction interval of the NIST handbook, on logarithms,
    because a strength can't be below 0."""
    logs = [math.log(v) for v in values]
    n = len(logs)
    mean = sum(logs) / n
    s = math.sqrt(sum((v - mean) ** 2 for v in logs) / (n - 1))
    reach = (_T[n - 2] if n - 2 < len(_T) else 2.04) * s * math.sqrt(1 + 1 / n)
    return math.exp(mean - reach), math.exp(mean + reach)


def measured(kind, wide, thick, long, force, load, sag, what='PULL', value=0.0):
    """{what: Pa} from one test. BEND: a bar on two supports, long apart, with a weight in its middle (ASTM D790). PULL, PRESS: force on a cut."""
    out = {}
    if kind == 'KNOWN':
        return {what: value} if value > 0 else {}
    if min(wide, thick) <= 0:
        return out
    if kind == 'BEND':
        if long <= 0:
            return out
        if force > 0:
            out['BEND'] = 3 * force * long / (2 * wide * thick ** 2)
        if load > 0 and sag > 0:
            out['STIFF'] = load * long ** 3 / (4 * wide * thick ** 3 * sag)
    elif force > 0:
        out['PULL' if kind == 'PULL' else 'PUSH'] = force / (wide * thick)
    return out


def ranges(key, way, tests=()):
    """{what: dict(low, high, source, values, own)} of a plastic. tests: [(plastic, way, {what: Pa})]. own: the user's tests decide.
    low is None if nobody measured it."""
    plastic, out = PLASTICS[key], {}
    way = min(way, len(plastic.ways) - 1)
    for what, row in plastic.ways[way][2].items():
        values = [found[what] for k, w, found in tests if k == key and w == way and found.get(what, 0) > 0]
        low, high, source = row or (None, None, "")
        own = len(values) >= 3
        if own:
            low, high = expect(values)
        elif values:                        # too few to say how much prints differ, so they can only make the range wider
            low, high = min([*values, *([low] if low else [])]), max([*values, *([high] if high else [])])
        out[what] = dict(low=low, high=high, source=source, values=values, own=own)
    return out


def ready(key, way, tests):
    """(whether there is enough of the user's own data for the main list, how many strengths, how many stiffnesses)."""
    found = ranges(key, way, tests)
    strong, stiff = max(len(found['PULL']['values']), len(found['BEND']['values'])), len(found['STIFF']['values'])
    return strong >= ENOUGH[0] and stiff >= ENOUGH[1], strong, stiff


def _stuff(key, way, tests, end, title):
    plastic, found = PLASTICS[key], ranges(key, way, tests)
    pull = found['PULL'][end]
    bend, push = (found[k][end] or pull for k in ('BEND', 'PUSH'))          # not measured: what it takes when pulled is on the safe side
    m = masses.Material(title, "Plastic", found['STIFF'][end], plastic.nu, plastic.density, pull, push, bend, pull / math.sqrt(3), 1.0,
                        plastic.color, plastic.about)
    m.theory, m.lasts, m.across = key, plastic.lasts, plastic.ways[way][0] == ACROSS
    return m


def stuff(key, way, grade='LOW', tests=(), proved=False):
    """The Material to count with. Its .other is the other end of the range."""
    way = min(way, len(PLASTICS[key].ways) - 1)
    title = f"{PLASTICS[key].name}, tested" if proved else PLASTICS[key].name
    m = _stuff(key, way, tests, 'low' if grade == 'LOW' or proved else 'high', title)
    m.other = _stuff(key, way, tests, 'high' if grade == 'LOW' or proved else 'low', title)
    m.weak = grade == 'LOW' or proved
    return m
