# SPDX-License-Identifier: GPL-3.0-or-later
"""The price list, and what a piece costs. US dollars, without tax. No bpy.

Every price was published where its link leads. What has no published price stays without one until the user types it: nothing is guessed.
"""
import math

INCH, FOOT, LB = 0.0254, 0.3048, 0.45359237
YARD3, FOOT3 = (3 * FOOT) ** 3, FOOT ** 3
UNITS = {'LB': "lb", 'BF': "board foot", 'FT3': "cubic foot", 'YD3': "cubic yard", 'EACH': "piece", 'KG': "kg"}


class Price:
    """low, high: what was asked. date: 'YYYY-MM' of it. series: the index of the government that it moves with, or None."""

    def __init__(self, name, unit, low, high, date, source, link, series, note=""):
        self.name, self.unit, self.low, self.high, self.date, self.source, self.link, self.series, self.note = name, unit, low, high, date, source, link, series, note

    @property
    def value(self):
        return None if self.low is None else (self.low + self.high) / 2


def _none(name, unit, note):
    return Price(name, unit, None, None, "", "", "", None, note)


LIST = {
    'STEEL': Price("Structural Steel", 'LB', 1.3365, 1.3365, "2026-05", "Allegany County, New York, bid for W shapes", "https://www.alleganyco.gov/wp-content/uploads/Material-Bid-Packet-2026-Final-1.pdf", "WPU101704"),
    'MILD': Price("Mild Steel", 'LB', 1.0125, 1.0125, "2026-06", "Ottawa County, Oklahoma, bid for A36 plate", "https://ottawaok.gov/file/bids/bid_tally_2026-2027.2_6-mo_bridge_materials_671.pdf", "WPU101704"),
    'HIGH': _none("High-Strength Steel", 'LB', "Mills quote A913 grade 65 by order"),
    'HSS': Price("Steel Tube", 'LB', 1.61, 1.74, "2026-12", "Material Price Book, A500 tube 3x3x1/4", "https://www.materialpricebook.com/prices/steel/a500-gr-b/square-tube/3x3x0.25", "WPU101706"),
    'PIPE': Price("Steel Pipe", 'LB', round(425.15 / (21 * 10.79), 4), round(425.15 / (21 * 10.79), 4), "2026-12", "Steel and Pipes, 21 ft of 4 in schedule 40 for $425.15",
                  "https://store.steelandpipes.com/products/black-steel-pipe-16", "WPU101706"),
    'STAINLESS': Price("Stainless Steel", 'LB', 2.79, 2.79, "2026-12", "Material Price Book, 304 angle 3x3x1/4", "https://www.materialpricebook.com/prices/stainless/304/angle", "WPU1017"),
    'ALUMINIUM': Price("Aluminum", 'LB', 4.52, 4.52, "2026-12", "Material Price Book, 6061 square tube 4x4x1/4", "https://www.materialpricebook.com/prices/aluminum/6061/square-tube", "WPU102501"),
    'FIR': Price("Lumber, Douglas Fir", 'BF', 29.98 / 20, 29.98 / 20, "2026-10", "The Stewart Lumber Co., each size and length by its own price",
                 "https://thestewartlumberco.com/wp-content/uploads/Dimentional-lumber10.8.26.pdf", "WPU0811"),
    'PINE': _none("Southern Pine", 'BF', "No shop with a published price was found"),
    'SPF': Price("Spruce-Pine-Fir", 'BF', 16.96 / 20, 16.96 / 20, "2026-12", "Chelsea Lumber, each size and length by its own price", "https://chelsealumber.com/dimensionallumberspf.html", "WPU0811"),
    'GLULAM': Price("Glued Timber", 'FT3', round(25.15 / (5.5 * 10.5 / 144), 3), round(25.15 / (5.5 * 10.5 / 144), 3), "2026-12", "Chinook Lumber, 5 1/2 x 10 1/2 in 24F-V4 for $25.15 a foot",
                    "https://www.chinooklumber.com/5-1-2-x10-1-2-glu-lam-beam-24f-v4.html", "WPU0811"),
    'CONCRETE3': Price("Concrete, 3,000 psi", 'YD3', 154.5, 154.5, "2026-01", "Gehring ready-mix price list", "https://gehringconcrete.com/Products/Ready-Mix-Products-Pricing", "WPU1333", "Without steel bars, forms and small-load fees"),
    'CONCRETE': Price("Reinforced Concrete", 'YD3', 162.5, 162.5, "2026-01", "Gehring ready-mix price list, 4,000 psi", "https://gehringconcrete.com/Products/Ready-Mix-Products-Pricing", "WPU1333", "Without steel bars, forms and small-load fees"),
    'CONCRETE6': _none("Concrete, 6,000 psi", 'YD3', "No published price was found. Without steel bars and forms"),
    'BRICK': Price("Brick", 'EACH', 0.63, 0.98, "2026-10", "Staxen masonry guide, modular brick", "https://www.getstaxen.com/pricing-guide/masonry", "WPU1342", "Without mortar"),
    'BLOCK': Price("Concrete Block", 'EACH', 1.25, 2.50, "2026-06", "Prime 3, yards in Los Angeles, 2026", "https://prime3.com/blog/concrete-block-prices-sizes-los-angeles", "WPU1331", "8 x 8 x 16 in. Without mortar and the concrete in the cores"),
    'PLA': Price("PLA", 'KG', 37.99, 37.99, "2026-12", "Printed Solid, Prusament at its regular price", "https://www.printedsolid.com/collections/prusament", None),
    'PETG': Price("PETG", 'KG', 37.99, 37.99, "2026-12", "Printed Solid, Prusament at its regular price", "https://www.printedsolid.com/collections/prusament", None),
    'PLANT': Price("Plant-Based Resin", 'KG', 74.0, 74.0, "2026-12", "Anycubic at its regular price", "https://store.anycubic.com/products/anycubic-plant-based-uv-resin", None, "Without supports"),
}

# What one board or timber costs: {(thick, wide): {length in ft: price}}, nominal inches
_SPF = (8, 10, 12, 14, 16, 18, 20), {
    (2, 4): (3.86, 4.72, 5.75, 6.68, 8.35, 9.79, 11.45), (2, 6): (5.55, 8.35, 10.76, 11.45, 13.55, 16.35, 18.96), (2, 8): (8.76, 10.98, 13.86, 14.86, 19.86, 23.45, 26.65),
    (2, 10): (9.30, 13.96, 16.96, 18.85, 23.85, 25.65, 29.35), (2, 12): (12.45, 16.15, 19.65, 21.86, 28.55, 35.90, 39.45)}
_FIR = (8, 10, 12, 14, 16, 20), {
    (2, 4): (5.98, 7.98, 9.71, 11.17, 13.56, 16.94), (2, 6): (9.16, 12.40, 15.09, 17.36, 21.05, 26.31), (2, 8): (12.45, 15.86, 19.30, 22.52, 26.94, 33.67),
    (2, 10): (19.51, 24.70, 29.98, 34.98, 41.73, 52.17), (2, 12): (22.32, 27.90, 36.72, 42.30, 54.64, 68.29), (4, 4): (19.68, 24.60, 29.52),
    (4, 6): (30.74, 38.42, 46.11, 53.79, 61.48, 76.84), (4, 8): (40.62, 50.78, 60.93, 71.09, 81.24, 101.55), (4, 10): (50.78, 63.47, 76.16, 88.86, 101.55, 126.94),
    (4, 12): (61.75, 77.18, 92.62, 108.06, 123.49, 154.36), (6, 6): (50.19, 62.73, 75.28, 87.83, 100.37, 125.46), (6, 8): (60.66, 75.82, 90.99, 106.15, 121.32, 151.64),
    (6, 10): (75.82, 94.78, 113.73, 132.69, 151.64, 189.55), (6, 12): (90.99, 113.73, 136.48, 159.23, 181.97, 227.46)}
BOARDS = {key: {size: dict(zip(lengths, row)) for size, row in table.items()} for key, (lengths, table) in (('SPF', _SPF), ('FIR', _FIR))}
REAL = {2: (1.5,), 4: (3.5,), 6: (5.5,), 8: (7.25, 7.5), 10: (9.25, 9.5), 12: (11.25, 11.5)}      # dry lumber, and timbers


def nominal(inches):
    """What a shop calls a side of that many inches, or None."""
    return next((name for name, sizes in REAL.items() if any(abs(inches - s) < 0.06 for s in sizes)), None)


def board_feet(size):
    """(board feet, nominal size or None) of a piece of wood. A size that shops know counts with its name, as they do."""
    long, wide, thick = size[0] / FOOT, size[1] / INCH, size[2] / INCH
    names = nominal(thick), nominal(wide)
    if None in names:
        return long * wide * thick / 12, None
    return long * names[0] * names[1] / 12, names


class Cost:
    """What a piece costs. value: dollars, or None without a price. how: how that was counted. count, unit: how much of it."""

    def __init__(self, count, unit, value, how):
        self.count, self.unit, self.value, self.how = count, unit, value, how


def number(x):
    return f"{x:,.0f}" if x >= 100 else f"{x:,.1f}" if x >= 10 else f"{x:,.2f}"


def _boards(key, size, times):
    """A beam or a deck of boards that are sold by the piece, or None."""
    table, long = BOARDS[key], size[0] / FOOT
    wide, thick = size[1] / INCH, nominal(size[2] / INCH)
    if thick is None:
        return None
    many, names = 1, (thick, nominal(wide))
    if names not in table:
        if thick != 2 or wide < 12.5:
            return None
        many, names = math.ceil(wide / 5.5 - 0.02), (2, 6)          # a deck: 2x6 boards side by side
    row = table[names]
    stock = next((s for s in sorted(row) if s >= long - 0.05), None)
    title = f"{names[0]}x{names[1]}"
    if stock is None:
        last = max(row)
        return Cost(many, "board", many * row[last] / last * long * times, f"{many} x {title}, {long:.1f} ft. Longer than the shop has, so by the foot")
    return Cost(many, "board", many * row[stock] * times, f"{many} x {title}, {stock} ft long")


def cost(piece, typed=0.0, times=1.0):
    """What a piece of api.pieces() costs. typed: the user's own price for the unit of its material, or 0. times: how far the index has moved."""
    key = piece['material']
    price = LIST.get(key)
    if price is None:
        return Cost(0, "", None, "This material is not in the price list")
    unit, size = price.unit, sorted(piece['size'], reverse=True)
    each = typed or (price.value * times if price.value is not None else None)
    if unit == 'BF':
        if not typed and key in BOARDS:
            found = _boards(key, size, times)
            if found:
                return found
        count, names = board_feet(size)
        how = f"{number(count)} board feet" + (f" of {names[0]}x{names[1]}" if names else "") + ("" if typed or each is None else ", as for a 2x10")
    elif unit == 'LB':
        count = piece['kg'] / LB
        how = f"{number(count)} lb"
    elif unit == 'KG':
        count = piece['kg']
        how = f"{number(count * 1000)} g" if count < 1 else f"{number(count)} kg"
    elif unit == 'FT3':
        count = piece['volume'] / FOOT3
        how = f"{number(count)} cubic feet"
    elif unit == 'YD3':
        count = piece['volume'] / YARD3
        how = f"{number(count)} cubic yards"
    else:                       # laid with joints of 3/8 in, so by the room that each one takes up in the wall
        room = {'BRICK': 4 * 8 * 8 / 3, 'BLOCK': 8 * 8 * 16}[key] * INCH ** 3
        count = math.ceil(piece['volume'] / room - 0.02)
        how = f"{count:,} {'bricks' if key == 'BRICK' else 'blocks'}"
    return Cost(count, unit, None if each is None else count * each, how)


def moved(price, table):
    """How far the index of a price has moved since its date, and the month up to which that is known: (factor, 'YYYY-MM') or (1.0, None).
    table: {series: {'YYYY-MM': value}}"""
    row = (table or {}).get(price.series) if price.series else None
    if not row or not price.date:
        return 1.0, None
    last = max(row)
    if last <= price.date or price.date not in row:         # the price is newer than the index
        return 1.0, None
    return row[last] / row[price.date], last


def series():
    return sorted({p.series for p in LIST.values() if p.series})


def read(answer):
    """{series: {'YYYY-MM': value}} from the answer of the Bureau of Labor Statistics. Raises ValueError."""
    if not isinstance(answer, dict) or answer.get('status') != 'REQUEST_SUCCEEDED':
        text = "; ".join(str(m) for m in (answer or {}).get('message', ())) if isinstance(answer, dict) else ""
        raise ValueError(text[:200] or "The answer can't be read")
    out = {}
    for one in answer.get('Results', {}).get('series', ()):
        row = {}
        for spot in one.get('data', ()):
            period = str(spot.get('period', ""))
            if period[:1] == 'M' and period[1:].isdigit() and 1 <= int(period[1:]) <= 12:      # M13 is the average of the year
                try:
                    value = float(spot['value'])
                except (KeyError, TypeError, ValueError):       # not published
                    continue
                if math.isfinite(value) and value > 0:
                    row[f"{int(spot['year']):04d}-{period[1:]}"] = value
        if row and one.get('seriesID') in series():
            out[one['seriesID']] = row
    if not out:
        raise ValueError("The answer has no numbers")
    return out
