# SPDX-License-Identifier: GPL-3.0-or-later
"""Rough limits of battery technologies, for a finished battery with its case.

Every row: label, Wh per litre of outer volume, charge rate, discharge rate (both in
multiples of the capacity per hour), round-trip efficiency, voltage sag at the full
discharge rate, and the extra drain of fast discharge (Peukert exponent minus 1).
Real products vary a lot, often by a factor of two. README.md lists the sources.
"""
from collections import namedtuple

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
    'ALKALINE': ("Alkaline (Single Use)", 320, 0.1, 0.35, 1.0, 0.14, 0.24),
    'PRIMARY': ("Lithium (Single Use)", 440, 0.1, 0.7, 1.0, 0.2, 0.0),
}
# How each one takes a charge. full: the volts that fill it, next to its rated volts. harm: the volts that damage it.
# trickle: the charge rate that it stands once it is full, where it does not simply stop by itself.
Charging = namedtuple('Charging', "again full harm trickle danger")
CHARGING = {
    'LFP': Charging(True, 1.14, 1.22, None, "It swells and wears out fast, and its electronics may cut it off"),
    'NMC': Charging(True, 1.17, 1.20, None, "Metallic lithium grows inside, and it can catch fire"),
    'LTO': Charging(True, 1.19, 1.30, None, "It builds up gas and swells"),
    'SODIUM': Charging(True, 1.33, 1.43, None, "It builds up gas and swells"),
    'LEAD': Charging(True, 1.225, 1.35, 0.01, "It boils off its water and gives off hydrogen, which can explode"),
    'NIMH': Charging(True, 1.25, 1.40, 0.05, "It gets hot and vents"),
    'NICD': Charging(True, 1.29, 1.45, 0.1, "It gets hot and vents"),
    'FLOW': Charging(True, 1.14, 1.21, None, "Its electrodes corrode, and it makes hydrogen"),
    'SUPERCAP': Charging(True, 1.06, 1.15, None, "It builds up gas and can burst"),
    'ALKALINE': Charging(False, 1.0, 1.0, None, "Gas builds up inside, so it can leak or burst"),
    'PRIMARY': Charging(False, 1.0, 1.0, None, "It can burst and catch fire"),
}
GENTLE = 0.6        # of the way from the rated volts to the full ones, which suits every kind


def _about(key, row):
    text = f"About {row[1]:g} Wh per liter. "
    if not CHARGING[key].again:
        return text + f"It can't be recharged. Gives up to {row[3]:g} C (1 C empties it in an hour)"
    return text + f"Charges at up to {row[2]:g} C and discharges at up to {row[3]:g} C (1 C empties it in an hour)"


def _items():
    """Files store the place in this list, so new kinds go at the end."""
    rows = [(key, row[0], _about(key, row)) for key, row in TECHNOLOGIES.items()]
    at = list(TECHNOLOGIES).index('ALKALINE')
    return tuple(rows[:at]) + (('CUSTOM', "Custom", "Set the values yourself"),) + tuple(rows[at:])


ITEMS = _items()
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
            self.takes = Charging(s.own_again, s.own_full / 100, 1.12 * s.own_full / 100, None,
                                  "It gets hot and wears out" if s.own_again else "It can leak, burst or catch fire")
            self.label = "This battery"
            self.efficiency, sag, self.extra = s.own_efficiency / 100, 0.05, 0.0
        else:
            _, density, charge, discharge, self.efficiency, sag, self.extra = \
                TECHNOLOGIES[s.technology]
            self.takes, self.label = CHARGING[s.technology], TECHNOLOGIES[s.technology][0].removesuffix(" (Single Use)")
        if not self.takes.again:
            self.efficiency = 0.0       # whatever goes in turns into heat and gas
        self.mesh_wh = density * litres
        self.wh = self._pick(s, s.battery_wh, self.mesh_wh, "Wh")
        if self.wh <= 0:
            raise ValueError(f"{s.id_data.name} has no volume, so it can't hold a charge. "
                             "Turn on Unrealistic Amounts and set its capacity")
        self.amps_out = self._pick(s, s.discharge_amps, discharge * self.wh / s.volts, "A out")
        self.amps_in = self._pick(s, s.charge_amps, charge * self.wh / s.volts, "A in")
        self.ohms = s.battery_ohms or max(
            sag * s.volts ** 2 / (max(discharge, 1e-6) * self.wh), 1e-6)

    def room(self, energy):
        """Watt-seconds that still go in before it stops taking a charge."""
        return (self.wh * 3600 - energy) / self.efficiency if self.takes.again else 1e30

    def wish(self, volts):
        """Amps that it would draw at these volts if nothing held them back."""
        return max(volts - self.volts, 0.0) / self.ohms

    @property
    def gentle(self):
        """Volts that charge it safely."""
        return round(self.volts * (1 + GENTLE * (self.takes.full - 1)), 2)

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
        if not self.takes.again:
            return f"{size}, up to {short(self.amps_out)} A out, not rechargeable"
        return f"{size}, up to {short(self.amps_out)} A out and {short(self.amps_in)} A in, full at " \
               f"{short(self.takes.full * self.volts)} V"
