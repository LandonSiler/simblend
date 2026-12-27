# SPDX-License-Identifier: GPL-3.0-or-later
"""Rough limits of battery technologies, for a finished battery with its case.

Every row: label, Wh per litre of outer volume, charge rate, discharge rate (both in
multiples of the capacity per hour), round-trip efficiency, voltage sag at the full
discharge rate, and the extra drain of fast discharge (Peukert exponent minus 1).
Real products vary a lot, often by a factor of two. README.md lists the sources.
"""

TECHNOLOGIES = {
    'LFP': ("Lithium Iron Phosphate", 200, 0.5, 1.0, 0.90, 0.05, 0.0),
    'NMC': ("Lithium Nickel (NMC)", 250, 0.7, 1.0, 0.90, 0.05, 0.0),
    'LTO': ("Lithium Titanate", 90, 5.0, 5.0, 0.88, 0.05, 0.0),
    'SODIUM': ("Sodium-Ion", 100, 0.5, 1.0, 0.90, 0.05, 0.0),
    'LEAD': ("Lead-Acid (AGM)", 90, 0.4, 1.0, 0.80, 0.05, 0.29),
    'NIMH': ("Nickel-Metal Hydride", 160, 0.4, 1.0, 0.66, 0.14, 0.0),
    'NICD': ("Nickel-Cadmium", 100, 1.0, 1.0, 0.80, 0.10, 0.0),
    'FLOW': ("Vanadium Flow", 15, 0.25, 0.25, 0.68, 0.05, 0.0),
    'SUPERCAP': ("Supercapacitor", 3.6, 70.0, 70.0, 0.95, 0.01, 0.0),
}
ITEMS = tuple(
    (key, row[0], f"About {row[1]:g} Wh per litre. Charges at up to {row[2]:g} C and "
                  f"discharges at up to {row[3]:g} C (1 C empties it in an hour)")
    for key, row in TECHNOLOGIES.items()) + (
    ('CUSTOM', "Custom", "Set the values yourself"),)
SLOW = 0.1      # discharge rate at which the capacity is rated


def short(x):
    """Three digits, without powers of ten for large numbers."""
    return f"{x:,.0f}" if abs(x) >= 100 else f"{x:.3g}"


class Limits:
    """What one battery can do. litres is the size of its mesh."""

    def __init__(self, s, litres):
        self.notes = []
        self.volts = s.volts
        if s.technology == 'CUSTOM':
            density, charge, discharge = s.own_density, s.own_charge, s.own_discharge
            self.efficiency, sag, self.extra = s.own_efficiency / 100, 0.05, 0.0
        else:
            _, density, charge, discharge, self.efficiency, sag, self.extra = \
                TECHNOLOGIES[s.technology]
        self.mesh_wh = density * litres
        self.wh = self._pick(s, s.battery_wh, self.mesh_wh, "Wh")
        if self.wh <= 0:
            raise ValueError(f"{s.id_data.name} has no volume, so it can't hold a charge. "
                             "Turn on Unrealistic Amounts and set its capacity")
        self.amps_out = self._pick(s, s.discharge_amps, discharge * self.wh / s.volts, "A out")
        self.amps_in = self._pick(s, s.charge_amps, charge * self.wh / s.volts, "A in")
        self.ohms = s.battery_ohms or max(
            sag * s.volts ** 2 / (max(discharge, 1e-6) * self.wh), 1e-6)

    def _pick(self, s, wanted, most, unit):
        """The user's number, held to the realistic most unless they allow more."""
        if not wanted:
            return most
        if wanted > most and not s.unrealistic:
            self.notes.append(f"{s.id_data.name}: {short(wanted)} {unit} is more than its size and "
                              f"technology allow, so {short(most)} is used. Unrealistic Amounts "
                              "lifts this")
            return most
        return wanted

    def drain(self, amps):
        """Energy used up for each unit delivered. Fast discharge wastes some."""
        rate = amps * self.volts / self.wh
        return max(rate / SLOW, 1.0) ** self.extra

    def text(self):
        size = f"{short(self.wh / 1000)} kWh" if self.wh >= 1000 else f"{short(self.wh)} Wh"
        return f"{size}, up to {short(self.amps_out)} A out and {short(self.amps_in)} A in"
