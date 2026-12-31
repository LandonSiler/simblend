# SPDX-License-Identifier: GPL-3.0-or-later
"""The accuracy check: builds small circuits, pipes and mixtures and compares what comes out with independent answers.

None of the expected values comes from SimBlend. They are from handbooks, from laws that can be worked out by hand, or from four free programs
whose input files are in the proof folder, so anyone can run them again. It runs in a hidden Blender, so an open scene is never touched.
Press Check the Numbers in the Sim tab, under Accuracy Check.
"""
import html
import importlib
import importlib.util
import json
import math
import os
import subprocess
import tempfile
import threading
import time
import zipfile
from types import SimpleNamespace

import numpy as np

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "proof")
PSI, GPM = 6894.757293, 6.30901964e-5
SOURCES = {     # key: (name, link, how to look it up)
    'law': ("Worked out by hand", "", "The formula stands in the row"),
    'ngspice': ("ngspice 42, circuit simulator", "https://ngspice.sourceforge.io", "Run proof/circuits.cir with: ngspice -b circuits.cir"),
    'epanet': ("EPANET 2.2, US EPA", "https://www.epa.gov/water-research/epanet", "Open proof/loops.inp and press Run"),
    'phreeqc': ("PHREEQC 3, USGS", "https://www.usgs.gov/software/phreeqc-version-3", "Run proof/solutions.pqi with phreeqc.dat"),
    'awg': ("NBS Circular 31, Copper Wire Tables", "https://nvlpubs.nist.gov/nistpubs/Legacy/circ/nbscircular31.pdf", "Ohms per km at 20 C"),
    'valve': ("Engineering ToolBox, minor loss coefficients", "https://engineeringtoolbox.com/minor-loss-coefficients-pipes-d_626.html", "The rows of the gate valve"),
    'usgs_o2': ("USGS Techniques and Methods 9-A6.2, table 6.2-2", "https://pubs.usgs.gov/tm/09/a6.2/tm9a6.2.pdf", "Fresh water at 760 mm Hg"),
    'crc_eq': ("CRC Handbook, equivalent conductivity of electrolytes", "https://diverdi.colostate.edu/all_courses/CRC%20reference%20data/equivalent%20conductivity%20of%20electrolytes.pdf", "At 25 C, times the concentration"),
    'crc_mass': ("CRC Handbook, electrical conductivity of aqueous solutions", "https://diverdi.colostate.edu/all_courses/CRC%20reference%20data/electrical%20conductivity%20of%20aqueous%20solutions.pdf", "At 20 C, by percent of mass"),
    'crc_heat': ("CRC Handbook, enthalpy of solution of electrolytes", "", "kJ/mol at 25 C, very dilute"),
    'emerson': ("Emerson and others 1975, quoted by the US EPA", "https://www.waterboards.ca.gov/waterrights/water_issues/programs/bay_delta/docs/cmnt081712/srcsd/usepa99update.pdf",
                "Share = 1 / (1 + 10^(0.09018 + 2729.92 / T - pH))"),
    'ebeling': ("Ebeling and others 2006, stoichiometry of nitrifiers", "", "4.18 g of oxygen and 7.05 g of alkalinity for each g of nitrogen"),
    'opensees': ("OpenSees, University of California, Berkeley", "https://opensees.berkeley.edu", "Run proof/frames.py after: pip install openseespy"),
    'hetenyi': ("Hetenyi 1946, Beams on Elastic Foundation", "", "Long beam with one load: P b / 2 k and P / 4 b, with b = (k / 4 E I)^(1/4)"),
    'purdue': ("Prof. Varma, Purdue University, CE 470, Chapter 4", "https://engineering.purdue.edu/~ahvarma/CE%20470/S17-CE470-AISC/Chapter-4/CE470-Ch-4-Compression-Design-K=1.pdf", "Examples 4.2 and 4.6, by the AISC steel code"),
    'tedds': ("Trimble Tekla Tedds, verification of a wood column", "https://help.trimble.com/doc/tekla-tedds/2026/ver_verification_example_axial_compression_of_wood_column_asd", "Its column stability factor CP, by the NDS"),
    'mst': ("Missouri S&T, timber problem 7.11", "https://web.mst.edu/jthomas/classes/5260/problem/07/011/index.html", "Its column stability factor CP, by the NDS"),
    'awc': ("American Wood Council, design examples E2.2 and E2.5", "https://awc.org", "Structural Wood Design Examples, single shear of nails and bolts by the yield limit equations"),
    'hud': ("US Department of Housing, Residential Structural Design Guide, chapter 7", "https://www.huduser.gov/portal/publications/destech/residential.html", "Pull-out of nails and lag screws"),
    'timoshenko': ("Timoshenko and Woinowsky-Krieger, Theory of Plates and Shells", "", "Tables 8 and 35"),
    'aisc': ("AISC Steel Construction Manual, table 1-1", "", "W12x26. The table counts the round corners between web and flange, which the mesh does not have"),
    'timmons': ("Timmons and Ebeling, Recirculating Aquaculture", "", "Ammonia = feed x protein share x 0.092"),
}


class Bench:
    """Builds descriptions in the scene of this Blender and collects the rows."""

    def __init__(self, package):
        import bpy
        self.context, self.rows, self.package = bpy.context, [], package
        self.api, self.model, self.reactor, self.solver = (importlib.import_module(f"{package}.{n}") for n in ('api', 'model', 'reactor', 'solver'))

    def row(self, area, what, got, want, unit, source, within=2.0, how="", limit=False):
        """within: percent, or an amount when it is text like '0.1 pH'. limit: a known weak spot, shown but not counted."""
        got, want = float(got), float(want)
        off = got - want
        if isinstance(within, str):
            fine, shown = abs(off) <= float(within.split()[0]) * 1.0000001, f"{off:+.3f}"
        else:
            share = 100 * off / abs(want)
            fine, shown = abs(share) <= within, f"{share:+.2f}%"
        self.rows.append(dict(area=area, what=what, got=got, want=want, unit=unit, source=source, within=within if isinstance(within, str) else f"{within:g}%",
                              how=how, off=shown, fine=bool(fine), limit=limit))

    def run(self, parts, joins, seconds, scale=1.0, connect=None, detail=(2, 10)):
        """parts: [(name, type, x or None, settings)]. Returns the simulation, worked out over these seconds."""
        found = []
        for name, kind, x, more in parts:
            item = {'name': name, 'type': kind, 'settings': {}}
            for key, value in more.items():
                (item if key in {'size', 'contents', 'tank', 'second_tank', 'heats', 'points', 'radius', 'location'} else item['settings'])[key] = value
            if x is not None and 'location' not in item:
                item['location'] = [x, 0, 0]
            found.append(item)
        settings = {'contact_ohms': 1e-6, 'time_scale': scale, **({'connect': connect} if connect else {})}
        self.api.build({'settings': settings, 'parts': found, 'connections': [list(j) for j in joins]}, clear=True)
        sim = self.model.Simulation(self.context)
        sim.begin(*detail)
        for f in range(max(round(seconds / sim.step_seconds), 2) + 1):
            sim.step(f)
        return sim

    def column(self, sim, name, what, domain='ELECTRIC'):
        k = list(sim.parts[domain]).index(name)
        return np.array(sim.record[domain]['table'])[:, k, self.model.COLUMNS.index(what)]

    def charge(self, sim, name):
        """Coulombs of the whole run. The first frame already takes one of the small steps."""
        amps = self.column(sim, name, 'flow')
        return amps[1:].mean() * ((len(amps) - 1) * sim.step_seconds + sim.dt)

    @staticmethod
    def times(sim, count):
        """Seconds at which the rows of a record hold."""
        return np.arange(count) * sim.step_seconds + sim.dt

    def glass(self, grams, celsius, seconds=0.0, step=5.0, air=False, footprint=1e-12):
        """A litre of a mixture. Returns (reactor, its row of numbers)."""
        flow = SimpleNamespace(contents=[SimpleNamespace(name=n, grams=g) for n, g in grams.items()], sources=(), celsius=celsius, sealed=False, stirred=True,
                               insulated=True, gas_psi=0.0)
        part = SimpleNamespace(obj=SimpleNamespace(name="Glass", flow_part=flow), role='TANK', nodes=[0], volume=1e-3, capacity=1.5e-3, still={},
                               footprint=1e-2 if air else footprint)
        sim = SimpleNamespace(parts={'FLUID': {"Glass": part}}, conc=None, clock=0.0, notes=[], electrodes=())
        engine = self.reactor.Reactor(sim, [part], ())
        sim.conc = engine.starting(part)[None].copy()
        gone = 0.0
        while gone < seconds:
            engine.run(sim.conc, {"Glass": 1e-3}, step)
            gone += step
        return engine, sim.conc[0]


def _r(name, x, ohms):
    return name, 'RESISTOR', x, dict(resistance=ohms, unrealistic=True, max_watts=1e6)


def _source(volts, **more):
    return 'G', 'GENERATOR', 0, dict(volts=volts, inner_ohms=1e-4, max_amps=1e4, **more)


def circuits(b):
    area = "Electricity"
    now = lambda sim, name, what: b.column(sim, name, what)[-1]
    s = b.run([_source(12), _r('R1', 2, 100), _r('R2', 4, 220), _r('R3', 4.1, 330)], [('G', 'R1.IN'), ('R1.OUT', 'R2.IN'), ('R1.OUT', 'R3.IN')], 0.2)
    both = 1 / (1 / 220 + 1 / 330)
    b.row(area, "100 ohm before 220 and 330 ohm side by side, on 12 V", now(s, 'R1', 'flow') * 1000, 12000 / (100 + both), "mA", 'law', 0.1, "I = 12 / (100 + 1 / (1/220 + 1/330))")
    b.row(area, "Heat of that 220 ohm resistor", now(s, 'R2', 'loss'), (12 * both / (100 + both)) ** 2 / 220, "W", 'law', 0.1, "P = V^2 / R")
    for awg, mm, ohms in ((12, 2.053, 5.211), (18, 1.024, 20.95), (4, 5.189, 0.8152)):
        s = b.run([_source(10), ('K', 'CABLE', None, dict(points=[[0.3, 0, 0], [10.3, 0, 0]], radius=mm / 2000, diameter=mm, length=100, unrealistic=True)),
                   ('L', 'LOAD', 10.5, dict(volts=10, watts=10))], [('G', 'K'), ('K', 'L')], 0.1)
        k = s.parts['ELECTRIC']['K']
        b.row(area, f"Copper wire of {awg} AWG", k.ohms / k.length * 1000, ohms, "ohm/km", 'awg', 0.5)
    r, c, h, f = 50.0, 47e-6, 0.1, 60.0
    s = b.run([_source(120, power_type='AC'), _r('R1', 2, r), ('L1', 'INDUCTOR', 4, dict(millihenries=h * 1000, coil_ohms=0.001)),
               ('C1', 'CAPACITOR', 6, dict(microfarads=c * 1e6, capacitor_type='FILM', rated_volts=600, unrealistic=True))],
              [('G', 'R1.IN'), ('R1.OUT', 'L1.IN'), ('L1.OUT', 'C1.IN')], 0.1)
    w = 2 * math.pi * f
    amps = 120 / math.hypot(r, w * h - 1 / (w * c))
    b.row(area, "50 ohm, 100 mH and 47 uF in a row on 120 V AC, 60 Hz", now(s, 'R1', 'flow'), amps, "A", 'law', 0.2, "I = V / sqrt(R^2 + (wL - 1/wC)^2)")
    b.row(area, "Volts across that capacitor", now(s, 'C1', 'across'), amps / (w * c), "V", 'law', 0.2, "V = I / wC")
    # What changes over time
    s = b.run([_source(10), _r('R1', 2, 1000), ('C1', 'CAPACITOR', 4, dict(microfarads=1000, capacitor_type='FILM', rated_volts=100, unrealistic=True))],
              [('G', 'R1.IN'), ('R1.OUT', 'C1.IN')], 3.2)
    v = b.column(s, 'C1', 'across')
    t = b.times(s, len(v))
    for at, want in ((1.0, 6.321206), (3.0, 9.502129)):
        b.row(area, f"1000 uF through 1000 ohm on 10 V, after {at:g} s", np.interp(at, t, v), want, "V", 'ngspice', 0.5, "charge_at: V = 10 (1 - exp(-t / RC))")
    s = b.run([('G', 'BATTERY', 0, dict(volts=10, battery_wh=1e4, battery_ohms=1e-4, charge_amps=1e3, discharge_amps=1e3, unrealistic=True)), _r('R1', 2, 1.2466371), ('L1', 'INDUCTOR', 4, dict(millihenries=1000, coil_ohms=0.01)),
               ('C1', 'CAPACITOR', 6, dict(microfarads=25330.296, capacitor_type='FILM', rated_volts=100, unrealistic=True))],
              [('G', 'R1.IN'), ('R1.OUT', 'L1.IN'), ('L1.OUT', 'C1.IN')], 2.2)
    v = b.column(s, 'C1', 'across')
    t = b.times(s, len(v))
    b.row(area, "1 H and 25,330 uF that ring at 1 Hz on 10 V, highest point", v.max(), 17.2925, "V", 'ngspice', 1.0, "ring_top")
    for at, want in ((1.0, 4.684649), (2.0, 7.177555)):
        b.row(area, f"The same after {at:g} s", np.interp(at, t, v), want, "V", 'ngspice', 2.0, f"ring_at{at:g}")
    s = b.run([('B', 'BATTERY', 0, dict(volts=12, battery_wh=10, fill=100, battery_ohms=1e-3, unrealistic=True)), ('L', 'LOAD', 2, dict(volts=12, watts=5))], [('B', 'L')], 3600, 200)
    v = b.column(s, 'B', 'store')
    b.row(area, "What 5 W take out of a battery in an hour", (v[0] - v[-1]) / (len(v) - 1) * 3600 / s.step_seconds, 5.0, "Wh", 'law', 1.0, "E = P t")
    # Diodes
    s = b.run([_source(5), ('D', 'DIODE', 2, {}), _r('R1', 4, 100)], [('G', 'D.IN'), ('D.OUT', 'R1.IN')], 0.2)
    b.row(area, "1N4001 and 100 ohm on 5 V", now(s, 'R1', 'flow') * 1000, 42.77637, "mA", 'ngspice', 3.0, "dio / 100 ohm")
    s = b.run([_source(5), _r('R1', 2, 220), ('D', 'LED', 4, dict(led_color='RED'))], [('G', 'R1.IN'), ('R1.OUT', 'D.IN')], 0.2)
    b.row(area, "Red LED and 220 ohm on 5 V", now(s, 'D', 'flow') * 1000, (5 - 1.820098) / 0.22, "mA", 'ngspice', 6.0, "(5 - led) / 220. LEDs of one type differ by more than this")
    for kind, name, want, swing in (('FULL', "Bridge rectifier", 14.74196, 1.004898), ('HALF', "One diode as rectifier", 15.01024, 2.23622)):
        s = b.run([_source(12, power_type='AC'), ('D', 'RECTIFIER', 2, dict(rectifier_type=kind, smoothing=1000)), _r('RL', 4, 100)], [('G', 'D.IN'), ('D.OUT', 'RL.IN')], 1.5)
        b.row(area, f"{name}, 12 V AC, 1000 uF, 100 ohm", now(s, 'RL', 'across'), want, "V", 'ngspice', 2.0, kind.lower() + "_avg")
        b.row(area, "Ripple of that", now(s, 'D', 'ripple'), swing, "V", 'ngspice', 10.0, kind.lower() + "_pp")
    s = b.run([_source(12, power_type='AC'), ('D', 'RECTIFIER', 2, dict(rectifier_type='FULL', smoothing=0)), _r('RL', 4, 100)], [('G', 'D.IN'), ('D.OUT', 'RL.IN')], 0.5)
    b.row(area, "Bridge rectifier without a capacitor, average", now(s, 'RL', 'across'), 9.334235, "V", 'ngspice', 2.0, "uns_avg")
    b.row(area, "Heat in its 100 ohm", now(s, 'RL', 'loss'), 10.6190 ** 2 / 100, "W", 'ngspice', 3.0, "uns_rms^2 / 100")
    s = b.run([_source(12), ('W', 'PWM', 2, dict(duty=30, khz=1)), _r('RL', 4, 10)], [('G', 'W.IN'), ('W.OUT', 'RL.IN')], 0.3)
    b.row(area, "PWM with 30% duty, 12 V into 10 ohm: heat", now(s, 'RL', 'loss'), 0.3 * 14.4, "W", 'law', 1.0, "P = duty V^2 / R")
    s = b.run([_source(12), ('M', 'MOTOR', 2, dict(volts=12, watts=60, motor_load=100, efficiency=80, spin_up=0.5, unrealistic=True))], [('G', 'M')], 6)
    b.row(area, "Motor of 60 W, 12 V and 80% efficiency at full load", now(s, 'M', 'flow'), 60 / 0.8 / 12, "A", 'law', 1.0, "I = P / (efficiency V)")
    # Current and chemistry
    tank = dict(size=[0.2, 0.2, 0.2], fill=50)
    s = b.run([_source(6), ('E', 'CELL', 2, dict(anode='PLATINUM', cathode='PLATINUM', plate_cm2=20, gap_cm=2, tank='T')), ('T', 'TANK', 5, dict(tank, sealed=True, contents={'Na2SO4': 50}))],
              [('G', 'E.IN')], 1800, 720)
    part, engine = s.parts['FLUID']['T'], s.engine
    charge = b.charge(s, 'E')
    b.row(area, "Hydrogen from water that a current splits, half an hour", (part.still.get('gas H2', 0) + s.conc[part.nodes[0]][engine.at['H2']] * part.volume * 1000) * 1000,
          charge / 2 / 96485.33 * 1000, "mmol", 'law', 1.0, "Faraday: n = I t / (2 F)")
    s = b.run([_source(1), ('E', 'CELL', 2, dict(anode='COPPER', cathode='COPPER', plate_cm2=20, gap_cm=2, tank='T')), ('T', 'TANK', 5, dict(tank, contents={'CuSO4': 80, 'H2SO4': 20}))],
              [('G', 'E.IN')], 1800, 720)
    charge = b.charge(s, 'E')
    b.row(area, "Copper that a current plates", s.parts['FLUID']['T'].still['Cu'] * 63.546, charge / 2 / 96485.33 * 63.546, "g", 'law', 1.0, "Faraday: m = I t M / (2 F)")
    s = b.run([('V', 'LOAD', 0, dict(volts=1, watts=0.01)), ('E', 'CELL', 2, dict(anode='ZINC', cathode='COPPER', plate_cm2=50, gap_cm=1, tank='T', second_tank='U')),
               ('T', 'TANK', 5, dict(tank, fill=80, contents={'ZnSO4': 161.4})), ('U', 'TANK', 7, dict(tank, fill=80, contents={'CuSO4': 159.6}))], [('V', 'E.IN')], 0.4)
    b.row(area, "Zinc and copper cell (Daniell)", abs(s.electrodes[0].back), 0.3419 + 0.7618, "V", 'law', 1.0, "Standard potentials: 0.342 - (-0.762)")


def _colebrook(re, rough):
    f = 0.02
    for _ in range(100):
        f = (-2 * math.log10(rough / 3.7 + 2.51 / re / math.sqrt(f))) ** -2
    return f


def _through(drop, length, dia, rough, hole, rho=998.0, mu=1e-3):
    """m3/s that a pressure drives through a pipe and a sharp hole, by halving."""
    low, high, area = 0.0, 1.0, math.pi * dia ** 2 / 4
    for _ in range(100):
        q = (low + high) / 2
        v = q / area
        re = max(rho * v * dia / mu, 1e-9)
        f = 64 / re if re < 2300 else _colebrook(re, rough / dia)
        low, high = (q, high) if f * length / dia * rho * v * v / 2 + rho / 2 * (q / hole) ** 2 < drop else (low, q)
    return low


def pipes(b):
    area, last = "Fluids", lambda sim, name, what: b.column(sim, name, what, 'FLUID')[-1]
    rho, g = 998.0, 9.80665
    hole = lambda mm: 0.62 * math.pi * (mm / 1000) ** 2 / 4
    for dia, length, psi, wall, rough in ((0.05, 200, 20, 'PLASTIC', 1.5e-6), (0.1, 500, 40, 'STEEL', 4.5e-5), (0.3, 1000, 30, 'IRON', 2.6e-4), (0.006, 300, 3, 'PLASTIC', 1.5e-6)):
        s = b.run([('S', 'SUPPLY', 0, dict(psi=psi, max_gpm=1e5)), ('K', 'PIPE', None, dict(points=[[0.2, 0, 0], [3, 0, 0]], radius=0.02, diameter=dia * 1000, length=length,
                   pipe_wall=wall, fittings=0, unrealistic=True)), ('O', 'DRAIN', 3.1, dict(opening=200))], [('S', 'K'), ('K', 'O')], 0.2)
        fall = float(s.parts['FLUID']['S'].shape.centre[2] - s.parts['FLUID']['O'].shape.centre[2])
        want = _through(psi * PSI + rho * g * fall, length, dia, rough, hole(200))
        b.row(area, f"{wall.capitalize()} pipe, {dia * 1000:g} mm, {length:,} m, {psi} psi", last(s, 'K', 'flow') / GPM, want / GPM, "gpm", 'law', 0.5,
              "Darcy and Weisbach with friction after Colebrook" if dia > 0.01 else "Hagen and Poiseuille: smooth flow")
    spots = {'A': (0, 0, 0), 'B': (2, 0, 0), 'C': (4, 0, 0), 'D': (2, 2, 0), 'E': (4, 2, 0)}
    rows = [('P1', 'A', 'B', 300, 150, 15.755), ('P2', 'B', 'C', 200, 100, 8.0455), ('P3', 'B', 'D', 250, 100, 7.7095), ('P4', 'D', 'E', 200, 80, 8.2438),
            ('P5', 'C', 'E', 250, 80, 7.5112), ('P6', 'C', 'D', 350, 60, 0.5343)]
    s = b.run([('S', 'SUPPLY', None, dict(psi=45, max_gpm=1e5, location=[-0.3, 0, 0], size=0.2))]
              + [(n, 'PIPE', None, dict(points=[spots[p], spots[q]], radius=0.01, diameter=mm, length=m, pipe_wall='STEEL', fittings=0, unrealistic=True)) for n, p, q, m, mm, _w in rows]
              + [('O', 'DRAIN', None, dict(location=[4.1, 2, 0], opening=40, size=0.2))],
              [('S', 'P1'), ('P1', 'P2'), ('P1', 'P3'), ('P2', 'P5'), ('P2', 'P6'), ('P3', 'P6'), ('P3', 'P4'), ('P4', 'P5'), ('P4', 'O'), ('P5', 'O')], 0.2, connect='LINKS')
    for name, *_more, want in rows:
        b.row(area, f"Pipe {name} in a network of two loops", abs(last(s, name, 'flow')) * 1000, want, "L/s", 'epanet', 1.0)
    for share, want in ((100, 0.15), (75, 0.26), (50, 2.1), (25, 17.0)):
        s = b.run([('S', 'SUPPLY', 0, dict(psi=10, max_gpm=1e5)), ('V', 'VALVE', 2, dict(opened=share, diameter=50)), ('O', 'DRAIN', 4, dict(opening=300))], [('S', 'V.IN'), ('V.OUT', 'O')], 0.2)
        q = last(s, 'V', 'flow')
        b.row(area, f"Loss coefficient K of a valve that is {share}% open", last(s, 'V', 'loss') / q / (rho / 2 * (q / (math.pi * 0.05 ** 2 / 4)) ** 2), want, "", 'valve', 1.0)
    s = b.run([('T', 'TANK', 0, dict(fill=100)), ('O', 'DRAIN', None, dict(opening=30, location=[0, 0, -0.7]))], [('T', 'O')], 300, 48)
    tank, k = s.parts['FLUID']['T'], next(p for p in s.parts['FLUID'].values() if p.role == 'PIPE')
    v, bottom = b.column(s, 'T', 'store', 'FLUID'), float(s.parts['FLUID']['O'].shape.centre[2])
    n = 3000
    dt, left, run = len(v) * s.step_seconds / n, tank.capacity, []
    small = hole(30)
    for _ in range(n):
        run.append(left)
        left = max(left - dt * _through(rho * g * (left / tank.footprint + tank.low - bottom), k.length, k.dia, 1.5e-6, small), 0.0) if left > 1e-4 else left
    want = np.interp(np.arange(len(v)) * s.step_seconds, np.arange(n) * dt, run)
    for share in (0.25, 0.6):
        at = int(len(v) * share)
        b.row(area, f"Water left in a tank with a 30 mm hole after {at * s.step_seconds:.0f} s", v[at] * 1000, want[at] * 1000, "L", 'law', 2.5, "Torricelli with a discharge coefficient of 0.62, step by step")
    s = b.run([('S', 'SUPPLY', 0, dict(psi=5, max_gpm=2)), ('T', 'TANK', 2, dict(fill=95, contents={'X': 10})), ('O', 'DRAIN', None, dict(opening=20, location=[4, 0, -1]))],
              [('S', 'T'), ('T', 'O')], 1800, 48)
    q, v, at = b.column(s, 'S', 'flow', 'FLUID'), b.column(s, 'T', 'store', 'FLUID'), s.mix.names.index('X')
    salt = np.array([x[s.parts['FLUID']['T'].nodes[0], at] for x in s.record['FLUID']['conc']])
    b.row(area, "Something dissolved that fresh water washes out", salt[-1] / salt[0] * 100, math.exp(-float((q / v)[:-1].sum()) * s.step_seconds) * 100, "% left", 'law', 1.0,
          "Well mixed tank: c = c0 exp(-q t / V)")


def heat(b):
    area = "Heat"
    s = b.run([_source(100), ('H', 'LOAD', 2, dict(volts=100, watts=1000, heats='T')), ('T', 'TANK', 5, dict(fill=50, insulated=True, contents={'NaCl': 1}))], [('G', 'H')], 1800, 60)
    tank = s.parts['FLUID']['T']
    count = len(s.record['FLUID']['table'])
    b.row(area, "What 1000 W warm half a tank in half an hour", s.conc[tank.nodes[0]][s.engine.at['~C']] - 20, 1000 * count * s.step_seconds / (tank.volume * 998.2 * 4184), "C", 'law', 1.0, "dT = P t / (m c)")
    for name, grams, want in (("Hydrochloric acid and lye, 0.5 mol/L", {'HCl': 18.229, 'NaOH': 19.998}, 55.8 * 0.5 / 4.184), ("Ammonia and hydrochloric acid, 0.5 mol/L", {'NH3': 8.516, 'HCl': 18.229}, 52.2 * 0.5 / 4.184)):
        b.row(area, name + ": gets warmer by", b.reactor.sample(grams, 60, 25)['warmest'] - 25, want, "C", 'law', 2.0, f"{want / 0.5 * 4.184:.1f} kJ for each mol of water that forms")
    for name, want in (('NaOH', -44.51), ('KOH', -57.61), ('CaCl2', -81.3), ('MgCl2', -160.0), ('MgSO4', -91.2), ('NaCl', 3.88), ('KCl', 17.22), ('NH4Cl', 14.78), ('KNO3', 34.89), ('NaNO3', 20.50)):
        engine, _row = b.glass({name: 1}, 25)
        gram, molar, little = engine.one_gram(name), engine._molar(name), 1e-4
        engine.water.setup(np.array([25.0]))
        ph, c = engine.water.solve((gram[:engine.nf] * molar * little)[None])
        inner = (float(engine.water.inner(c, ph)[0]) - 1e-7 * b.reactor.matter.WATER[2]) / little
        b.row(area, f"Heat of dissolving {name}", inner - gram[engine.at['~E']] * molar, want, "kJ/mol", 'crc_heat', '1.5 kJ', "Below 0 it warms the water, above 0 it cools it")


def mixtures(b):
    with open(os.path.join(HERE, "solutions.json"), encoding="utf-8") as file:
        data = json.load(file)
    for case in data['ph']:
        engine, row = b.glass(case['grams'], case['celsius'])
        label = " + ".join(f"{g / engine._molar(n) * 1000:g} mmol/L {n}" for n, g in case['grams'].items())
        b.row("Chemistry: pH", f"{label} at {case['celsius']} C", row[engine.at['~pH']], case['ph'], "", 'phreeqc', '0.1 pH')
    area = "Chemistry: what dissolves"
    for name, grams, celsius, air, key, ion, within in (
            ("Chalk in closed water", {'CaCO3': 1}, 20, False, 'calcite closed 20', 'Ca2+', 5.0), ("Chalk in closed water", {'CaCO3': 1}, 60, False, 'calcite closed 60', 'Ca2+', 5.0),
            ("Chalk in water that touches air", {'CaCO3': 1}, 20, True, 'calcite air 20', 'Ca2+', 5.0), ("Gypsum", {'CaSO4': 20}, 20, False, 'gypsum 20', 'Ca2+', 5.0),
            ("Gypsum", {'CaSO4': 20}, 60, False, 'gypsum 60', 'Ca2+', 5.0), ("Gypsum in 0.1 mol/L of salt", {'CaSO4': 20, 'NaCl': 5.844}, 20, False, 'gypsum in 0.1 NaCl', 'Ca2+', 5.0),
            ("Tooth mineral", {'Ca5(PO4)3OH': 1}, 20, False, 'apatite', 'Ca2+', 5.0)):
        engine, row = b.glass(grams, celsius, 4e6 if air else 1000, 2e4 if air else 5.0, air)
        want = data['solids'][key]
        b.row(area, f"{name}, {celsius} C: calcium in the water", row[engine.at[ion]] * 1000, want['ca'] * 1000, "mmol/L", 'phreeqc', within)
        b.row(area, "pH of that", row[engine.at['~pH']], want['ph'], "", 'phreeqc', '0.1 pH')
    hold, steam = b.reactor.Reactor._holds, b.reactor.Reactor._steam
    for t, want in ((0, 14.62), (5, 12.77), (10, 11.29), (15, 10.08), (20, 9.09), (25, 8.26), (30, 7.56), (35, 6.95), (40, 6.41)):
        b.row(area, f"Oxygen from the air at {t} C", float(hold('O2', t)) * 0.2095 * (1 - steam(t)) * 31998, want, "mg/L", 'usgs_o2', 1.0)
    engine, row = b.glass({'NaCl': 1e-9}, 20, 4e6, 2e4, True)
    b.row(area, "pH of clean rain, from the CO2 of the air", row[engine.at['~pH']], data['solids']['water in air']['ph'], "", 'phreeqc', '0.05 pH')


def conducting(b):
    area = "Chemistry: conductivity"
    mass = b.reactor.matter.chemistry.molar_mass
    found = lambda grams, celsius: b.glass(grams, celsius)[0].conductivity(0)
    for name, z, *rows in (('NaCl', 1, 123.68, 118.45, 106.69), ('KCl', 1, 146.88, 141.2, 128.9), ('HCl', 1, 421.15, 411.8, 391.13), ('NaOH', 1, 244.6, 237.9), ('CaCl2', 2, 130.3, 120.3, 102.41),
                           ('MgCl2', 2, 124.15, 114.49, 97.05), ('BaCl2', 2, 134.27, 123.88, 105.14), ('Na2SO4', 2, 124.09, 112.38, 89.94), ('CuSO4', 2, 115.2, 83.08, 50.55),
                           ('ZnSO4', 2, 114.47, 84.87, 52.61), ('AgNO3', 1, 130.45, 124.7, 109.09), ('NH4Cl', 1, 146.7, 141.21, 128.69), ('CH3COONa', 1, 88.5, 83.72, 72.76)):
        for c, value in zip((0.001, 0.01, 0.1), rows):
            b.row(area, f"{name}, {c / z:g} mol/L at 25 C", found({name: c / z * mass(name)}, 25), value * c, "mS/cm", 'crc_eq', 10.0 if name in {'CuSO4', 'ZnSO4'} else 5.0)
    for name, *rows in (('NaCl', 8.2, 16.0, 30.2, 70.1), ('KCl', 8.2, 15.7, 29.5, 71.9), ('NH4Cl', 10.5, 20.4, 40.3, 95.3), ('CaCl2', 8.1, 15.7, 29.4, 67.0), ('Na2SO4', 5.9, 11.2, 19.8, 42.7),
                        ('NaHCO3', 4.2, 8.2, 15.0, 31.4), ('KH2PO4', 3.0, 5.9, 11.0, 25.0), ('NaOH', 24.8, 48.6, 93.1), ('MgSO4', 4.1, 7.6, 13.3, 27.4), ('CuSO4', 2.9, 5.4, 9.3, 19.0),
                        ('Na2CO3', 7.0, 13.1, 23.3, 47.0), ('H2SO4', 24.3, 47.8, 92.0, 211.0)):
        for share, value in zip((0.5, 1, 2, 5), rows):
            weak = name in {'MgSO4', 'CuSO4', 'Na2CO3', 'H2SO4'} and share > 0.5
            b.row(area, f"{name}, {share:g}% at 20 C", found({name: 10 * share * (0.998 + 0.0075 * share)}, 20), value, "mS/cm", 'crc_mass', 20.0 if name in {'MgSO4', 'CuSO4'} else 15.0, "Strong solutions of ions with two charges come out too low" if weak else "", weak)


def aquaponics(b):
    area = "Aquaponics"
    spec = importlib.util.spec_from_file_location("simblend_aquaponics", os.path.join(os.path.dirname(HERE), "extensions", "flow_aquaponics", "aquaponics.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    library = module.Library()
    for t, ph in ((10, 7.0), (20, 7.0), (25, 7.0), (25, 8.0), (28, 8.0), (20, 8.5), (25, 9.0)):
        k = library._constants(t, 0)['kn']
        b.row(area, f"Share of ammonia that is toxic, {t} C and pH {ph:g}", 100 * k / (10 ** -ph + k), 100 / (1 + 10 ** (0.09018 + 2729.92 / (t + 273.15) - ph)), "%", 'emerson', 2.0)
    for t, want in ((10, 11.29), (20, 9.09), (30, 7.56)):
        b.row(area, f"Oxygen in a fish tank at {t} C", library._gas(t, 1.0, 427)[0], want, "mg/L", 'usgs_o2', 1.0)
    rule = {r['id']: r['amounts'] for r in library.data['reactions']}
    one, two = rule['ammonia_oxidation'], rule['nitrite_oxidation']
    b.row(area, "Oxygen that bacteria take for a gram of ammonia nitrogen", -one['oxygen'] - two['oxygen'] * one['nitrite'], 4.18, "g", 'ebeling', 3.0)
    base = (1 / 14.007 + (one['nitrite'] - one['nitrite'] * two['ammonia_total']) / 14.007) * 50.04
    b.row(area, "Alkalinity that they use up for it", base, 7.05, "g", 'ebeling', 3.0)
    feed, out = library.data['feeds']['tilapia_32'], library.data['fish_excretion']['retained_solid_dissolved']['N'][2]
    b.row(area, "Ammonia nitrogen from a kg of feed with 32% protein", feed['elements_g_per_kg']['N'] * out, 1000 * 0.32 * 0.092, "g", 'timmons', 8.0)


def _block(b, name, middle, size, **more):
    s = np.array(size) / 2
    points = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * s + middle
    faces = (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)
    return b.building.Piece(name, points, [t for q in faces for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))], np.eye(3), **more)


def structures(b):
    area = "Loads"
    b.building, statics, masses = (importlib.import_module(f"{b.package}.{n}") for n in ('building', 'statics', 'masses'))
    block, Building = lambda *a, **m: _block(b, *a, **m), b.building.Building
    E, G_ = 29000 * masses.KSI, 29000 * masses.KSI / 2.6
    # One bar
    build = Building([block("Post", (0, 0, 1.5), (0.1, 0.1, 3))], own_weight=False).solve(pushes=[((0, 0, 3), (1000, 0, 0))])
    post, inertia = build.solid[0], 0.1 ** 4 / 12
    b.row(area, "Steel post of 0.1 x 0.1 x 3 m, 1 kN sideways on its top: moves by", post.shift * 1000, (1000 * 27 / (3 * E * inertia) + 1000 * 3 / (G_ * 0.01 * 5 / 6)) * 1000, "mm", 'law', 0.1, "P L^3 / (3 E I) + P L / (G A 5/6)")
    b.row(area, "Stress at its foot", post.stress_high.max() / 1e6, 3000 * 0.05 / inertia / 1e6, "MPa", 'law', 0.1, "M c / I")
    build = Building([block("Post", (0, 0, 1.5), (0.1, 0.1, 3))], own_weight=False).solve(pushes=[((0, 0, 3), (0, 0, -1000))])
    b.row(area, "Load that buckles that post, free at its top", build.factor, math.pi ** 2 * E * inertia / 36 / 1000, "kN", 'law', 0.5, "Euler: pi^2 E I / (2 L)^2")
    build = Building([block("Post", (0, 0, 1.5), (0.1, 0.1, 3), material='FIR')]).solve()
    b.row(area, "What the ground carries below a wooden post of that size", build.stood, 0.03 * 510 * 9.80665, "N", 'law', 0.1, "volume x density x g")
    # A beam on two rocks, hinged
    rocks = [block("Rock", (x, 0, -0.1), (0.02, 0.4, 0.2), kind='SUPPORT') for x in (0, 4)]
    beam = block("Beam", (2, 0, 0.1), (4.0, 0.1, 0.2), pinned=True, line_load=5000)
    build = Building([beam, *rocks], on_ground=False, own_weight=False, gap=0.001).solve()
    span = float(np.ptp([build.frame.nodes[n][0] for n in build.frame.held]))
    b.row(area, "Beam of 0.1 x 0.2 x 4 m on two hinges, 5 kN on each meter: bending in its middle", build.solid[0].force[4].max() / 1000, 5 * span ** 2 / 8 - 5 * ((4 - span) / 2) ** 2 / 2, "kN m", 'law', 0.5, "q L^2 / 8, less what the ends that stick out take away")
    # Two structures in OpenSees
    leg = lambda n, x, y, s, h: block(n, (x, y, h / 2), (s, s, h))
    build = Building([leg("A", 0, 0, 0.12, 3), leg("B", 4, 0, 0.12, 3), block("T", (2, 0, 3.1), (4.12, 0.1, 0.2))], own_weight=False)
    build.solve(pushes=[((2, 0, 3.1), (0, 0, -20000)), ((-0.06, 0, 3.1), (5000, 0, 0))])
    a, c, top = build.solid
    name = "Steel frame of two columns and a beam, 20 kN down and 5 kN sideways: "
    b.row(area, name + "beam goes down by", -build.moved(top, [(2, 0, 3.1)])[0][0, 2] * 1000, 1.3792740, "mm", 'opensees', 0.5, "frame()")
    b.row(area, name + "sways by", build.moved(top, [(-0.06, 0, 3.1)])[0][0, 0] * 1000, 1.9448922, "mm", 'opensees', 0.5, "frame()")
    for foot, k, want, what, unit in ((a, 2, 8110.265, "left foot pushes up", "N"), (c, 2, 11889.735, "right foot pushes up", "N"), (a, 4, -1829.814, "bending of the left foot", "N m"), (c, 4, -6111.245, "bending of the right foot", "N m")):
        b.row(area, name + what, build.frame.react[foot.nodes[0]][k], want, unit, 'opensees', 0.5, "frame()")
    legs = [leg(f"L{k}", x, y, 0.06, 0.8) for k, (x, y) in enumerate(((0.1, 0.1), (1.5, 0.1), (1.5, 1.1), (0.1, 1.1)))]
    build = Building([*legs, block("Plate", (0.8, 0.6, 0.81), (1.6, 1.2, 0.02), area_load=10000)], own_weight=False).solve()
    name = "Steel plate of 20 mm on four legs, 10 kN/m2: "
    b.row(area, name + "goes down in its middle by", -build.moved(build.solid[-1], [(0.8, 0.6, 0.81)])[0][0, 2] * 1000, 1.3943047, "mm", 'opensees', 5.0, "table()")
    b.row(area, name + "bending at the foot of a leg", build.frame.react[build.solid[0].nodes[0]][4], 380.777, "N m", 'opensees', 2.0, "table()")
    # Lying on the ground
    k, name = 100 * b.building.PCI * 0.1, "Steel bar of 0.1 x 0.1 m that lies on clay, "
    build = Building([block("Bar", (0, 0, 0.05), (16, 0.1, 0.1))], soil='CLAY', gap=0.001).solve(pushes=[((0, 0, 0.05), (0, 0, -10000))])
    bar, bend = build.solid[0], (k / (4 * E * inertia)) ** 0.25
    b.row(area, name + "10 kN on a long one: sinks by", -bar.moves[:, 2].min() * 1000, (10000 * bend / (2 * k) + bar.weight * 9.80665 / 16 / k) * 1000, "mm", 'hetenyi', 1.0)
    b.row(area, name + "10 kN on a long one: bending", bar.force[4].max(), 10000 / (4 * bend), "N m", 'hetenyi', 2.0, "His beam has no shear. With it, as here, a little less")
    build = Building([block("Bar", (2, 0, 0.05), (4, 0.1, 0.1))], soil='CLAY', gap=0.001).solve(pushes=[((0.4, 0, 0.05), (0, 0, -20000))])
    bar = build.solid[0]
    for what, got, want, unit in (("sinks at that end by", -bar.moves[0, 2] * 1000, 9.360572, "mm"), ("lifts off at the far end by", bar.moves[-1, 2] * 1000, 7.110747, "mm"),
                                  ("bending", np.abs(bar.force[4]).max(), 2389.628, "N m")):
        b.row(area, name + "4 m long, 20 kN near one end: " + what, got, want, unit, 'opensees', 1.0, "ground()")
    k = 100 * b.building.PCI
    build = Building([block("Plate", (0, 0, 0.02), (5, 5, 0.04))], soil='CLAY', gap=0.001, detail=2).solve(pushes=[((0, 0, 0.02), (0, 0, -50000))])
    b.row(area, "Large steel plate of 40 mm on clay, 50 kN in its middle: sinks by", -build.solid[0].moves[..., 2].min() * 1000,
          (50000 / 8 / math.sqrt(k * E * 0.04 ** 3 / 12 / (1 - 0.3 ** 2)) + 0.04 * 7850 * 9.80665 / k) * 1000, "mm", 'timoshenko', 2.0, "P / (8 (k D)^(1/2))")
    # Plates from the tables
    for edge, name, move, bend in ((0, "resting on all edges", 0.00406, 0.0479), (1, "with clamped edges", 0.00126, 0.0231)):
        f, n = statics.Frame(), 16
        for i in range(n + 1):
            for j in range(n + 1):
                f.node((2 * i / n, 2 * j / n, 0))
                if i in (0, n) or j in (0, n):
                    f.hold(i * (n + 1) + j, range(6) if edge else (0, 1, 2, 5, *((3,) if i in (0, n) else ()), *((4,) if j in (0, n) else ())))
        for i in range(n):
            for j in range(n):
                f.shell([(i + x) * (n + 1) + j + y for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))], 0.01, E, 0.3, load=(0, 0, -1000))
        f.solve()
        stiff = E * 1e-6 / 12 / 0.91
        b.row(area, f"Square plate {name}: middle goes down", -f.u[8 * 17 + 8, 2] * stiff / 1000 / 16, move, "q a^4 / D", 'timoshenko', 1.0)
        b.row(area, f"Square plate {name}: bending in the middle", f.moment_shell(8 * 16 + 8, -1, -1)[0][0] / 4000, bend, "q a^2", 'timoshenko', 1.5)
    # A printed bar on two supports, as in a bend test, and a printed column. Both against its weakest strengths
    theory = importlib.import_module(f"{b.package}.theory")
    print_ = theory.stuff('PLA', 0)
    build = Building([block("Bar", (0, 0, 0.005), (0.202, 0.02, 0.01), material=print_, pinned=True), *(block("Rock", (x, 0, -0.05), (0.002, 0.03, 0.1), kind='SUPPORT') for x in (-0.1, 0.1))],
                     on_ground=False, own_weight=False, gap=0.0005).solve(pushes=[((0, 0, 0.005), (0, 0, -100))])
    b.row(area, "Printed PLA bar of 20 x 10 mm, 0.2 m between supports, 100 N in the middle: share of its breaking strength", build.solid[0].use, 3 * 100 * 0.2 / (2 * 0.02 * 0.01 ** 2) / 42.5e6, "", 'law', 2.0, "3 F L / (2 b d^2) as in ASTM D790, over 42.5 MPa")
    b.row(area, "That bar bends by", build.solid[0].sag * 1000, 100 * 0.2 ** 3 / (4 * 1.71e9 * 0.02 * 0.01 ** 3) * 1000, "mm", 'law', 5.0, "F L^3 / (4 b d^3 E) as in ASTM D790, which leaves out shear and the ends")
    # Shapes and the rules of the codes
    loads = importlib.import_module(f"{b.package}.loads")
    ring = np.array(loads._wide(12.2, 6.49, 0.38, 0.23))
    s, i = masses.Shape(np.stack((ring, np.roll(ring, -1, 0)), 1)), masses.INCH
    for what, got, want, unit in (("area", s.area / i ** 2, 7.65, "in2"), ("I of the strong axis", s.iy / i ** 4, 204, "in4"), ("I of the weak axis", s.iz / i ** 4, 17.3, "in4"),
                                  ("section modulus", s.modulus()[0] / i ** 3, 33.4, "in3"), ("weak radius of gyration", s.radius[1] / i, 1.51, "in")):
        b.row(area, f"Steel beam W12x26: {what}", got, want, unit, 'aisc', 2.0)
    steel, wood = masses.MATERIALS, lambda push, least: masses._wood("", 1.6e6, least, 500, 575, push, 900, 180, (0, 0, 0), "")
    for kind, slim, want, what in (('MILD', 96.77, 21.99, "W14x74 of A36 steel, KL/r 96.8"), ('STEEL', 87.43, 28.59, "WT12x81 of A992 steel, KL/r 87.4")):
        b.row(area, f"Critical stress of a column, {what}", masses.allowed_push(steel[kind], slim, 1) * 1.67 / masses.KSI, want, "ksi", 'purdue', 0.5, "AISC 360, E3")
    for size, long, push, least, want, source in ((3.5, 120, 1450, 0.51e6, 0.232, 'tedds'), (5.5, 120, 525, 0.44e6, 0.801, 'tedds'), (3.5, 36, 1725, 0.62e6, 0.9116, 'mst'), (3.5, 72, 1725, 0.62e6, 0.5576, 'mst'),
                                                  (3.5, 108, 1725, 0.62e6, 0.2872, 'mst'), (3.5, 144, 1725, 0.62e6, 0.1678, 'mst')):
        m = wood(push, least)
        b.row(area, f"Wood post of {size} in and {long / 12:g} ft, share of its strength that buckling leaves", masses.allowed_push(m, long, size / math.sqrt(12)) / m.push, want, "", source, 0.5, "NDS 3.7.1")
    rules = importlib.import_module(f"{b.package}.fasten")
    for what, lot, wants in (("Nail 0.148 in thick, 2.25 in into the second piece with its point", (0.148, 2.25 - 0.148, 0.75, 4650, 4650, 90000), (658, 235, 219, 230, 105, 118)),
                             ("Bolt of 1/2 in through two boards of 3.5 in", (0.5, 3.5, 3.5, 4800, 4800, 45000), (2100, 2100, 966, 957, 957, 663))):
        for (mode, got), want in zip(rules.modes(*lot).items(), wants):
            b.row(area, f"{what}, yield mode {mode}", got, want, "lb", 'awc', 0.6, "NDS 12.3.1")
    for key, want, how in (('NAIL:16d', 1380 * 0.5 ** 2.5 * 0.162, "1380 G^2.5 D"), ('LAG:0.5x4', 1800 * 0.5 ** 1.5 * 0.5 ** 0.75, "1800 G^1.5 D^0.75")):
        b.row(area, f"Pull-out of a {rules.SIZES[key].title} in Douglas fir, for each inch in the wood", rules.pull_out(rules.SIZES[key], 'FIR', 1 + rules.SIZES[key].tip), want, "lb", 'hud', 0.5, how)


def everything(package, tell=print):
    """All rows, area by area."""
    b = Bench(package)
    for part in (circuits, pipes, heat, mixtures, conducting, aquaponics, structures):
        before = time.perf_counter()
        part(b)
        tell(f"{part.__name__}: {time.perf_counter() - before:.1f} s")
    return b.rows


# ---- the page that shows it

LOOK = """body{margin:0;font:15px/1.5 'Segoe UI',system-ui,sans-serif;color:#24364a;background:linear-gradient(160deg,#fff,#eaf4fb 60%,#f6effb)fixed}
main{max-width:1080px;margin:0 auto;padding:48px 32px 96px}h1{font-weight:300;font-size:38px;letter-spacing:.04em;margin:0}h2{font-weight:400;font-size:22px;margin:48px 0 12px}
.sub{color:#5b7086;margin:8px 0 32px;max-width:70ch}.cards{display:flex;flex-wrap:wrap;gap:16px}.card{background:#ffffffcc;border:1px solid #bcdcf0;padding:16px 22px;min-width:150px;clip-path:polygon(14px 0,100% 0,100% calc(100% - 14px),calc(100% - 14px) 100%,0 100%,0 14px)}
.card b{display:block;font-size:26px;font-weight:300;color:#0b6ea8}table{width:100%;border-collapse:collapse;background:#ffffffd9;border:1px solid #cfe4f2}th{font-weight:500;text-align:left;color:#0b6ea8;background:#eef7fd}
th,td{padding:9px 14px;border-bottom:1px solid #e2eef6;vertical-align:top}td.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.ok{color:#0d7a55}.no{color:#b3261e;font-weight:600}.lim{color:#8a5a00}
small{color:#5b7086}a{color:#0b6ea8}ul{padding-left:20px}.wide{overflow-x:auto}"""


def _n(x):
    return f"{x:,.4g}" if abs(x) < 1e4 else f"{x:,.0f}"


def page(rows, version, when):
    """The report as one HTML file that needs nothing else."""
    say = html.escape
    counted, limits = [r for r in rows if not r['limit']], [r for r in rows if r['limit']]
    good = sum(r['fine'] for r in counted)
    out = ["<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>SimBlend Accuracy Check</title>",
           f"<style>{LOOK}</style><main><h1>SimBlend Accuracy Check</h1><p class=sub>SimBlend {say(version)}, {say(when)}. Every row was built and worked out just now. ",
           "The expected values come from handbooks, from laws, or from free programs that you can run yourself. None of them comes from SimBlend.</p>",
           f"<div class=cards><div class=card><b>{good} of {len(counted)}</b>agree with their source</div>"]
    areas = list(dict.fromkeys(r['area'] for r in rows))
    for area in areas:
        some = [r for r in counted if r['area'] == area]
        out.append(f"<div class=card><b>{sum(r['fine'] for r in some)} / {len(some)}</b>{say(area)}</div>")
    out.append("</div>")
    for area in areas:
        out.append(f"<h2>{say(area)}</h2><div class=wide><table><tr><th>What was tried<th>SimBlend<th>Expected<th>Off by<th>Allowed<th>Source</tr>")
        for r in rows:
            if r['area'] != area:
                continue
            kind, text = ('lim', "known limit") if r['limit'] else ('ok', "agrees") if r['fine'] else ('no', "differs")
            name, link, _look = SOURCES[r['source']]
            out.append(f"<tr><td>{say(r['what'])}" + (f"<br><small>{say(r['how'])}</small>" if r['how'] else "") + f"<td class=n>{_n(r['got'])} {say(r['unit'])}<td class=n>{_n(r['want'])} {say(r['unit'])}"
                       f"<td class='n {kind}'>{r['off']}<br><small>{text}</small><td class=n>{say(r['within'])}<td><small>{say(name)}</small></tr>")
        out.append("</table></div>")
    out.append("<h2>Where to look the numbers up</h2><ul>")
    for name, link, look in (SOURCES[k] for k in SOURCES if any(r['source'] == k for r in rows)):
        out.append("<li>" + (f"<a href='{say(link)}'>{say(name)}</a>" if link else say(name)) + f": {say(look)}")
    folder = "file:///" + HERE.replace(os.sep, "/").lstrip("/")
    out.append(f"</ul><p class=sub>The proof folder is <a href='{say(folder)}'>{say(HERE)}</a></p>")
    if limits:
        out.append("<h2>Known limits</h2><p class=sub>Rows marked as a known limit are shown but not counted. Strong solutions, above about 1% by mass, of ions with two charges come out "
                   "up to 35% too low in conductivity. Liquids keep the density and thickness that the Network tab sets, whatever is dissolved in them or how warm they are.</p>")
    return "".join(out) + "</main></html>"


# ---- the hidden Blender

RUN = """
import bpy, importlib, json, sys
path, goal, name = sys.argv[-3:]
bpy.ops.extensions.package_install_files(filepath=path, repo='user_default', enable_on_install=True)
name = 'bl_ext.user_default.' + name
rows = importlib.import_module(name + '.proof').everything(name)
with open(goal, 'w', encoding='utf-8') as file:
    json.dump(rows, file)
print('SIMBLEND CHECKED')
"""
now = {'busy': False, 'fault': "", 'rows': None, 'path': ""}


def _work(blender, version, goal):
    """Check this version in a hidden Blender with settings of its own, and write the page. No bpy, for a thread."""
    here = os.path.dirname(HERE)
    try:
        with tempfile.TemporaryDirectory(prefix="simblend_proof_", ignore_cleanup_errors=True) as home:
            pack, script, found = (os.path.join(home, n) for n in ("simblend.zip", "run.py", "rows.json"))
            with zipfile.ZipFile(pack, "w") as file:
                for root, dirs, names in os.walk(here):
                    dirs[:] = [d for d in dirs if d != "__pycache__"]
                    for name in names:
                        full = os.path.join(root, name)
                        file.write(full, os.path.relpath(full, here).replace(os.sep, "/"))
            with open(script, "w", encoding="utf-8") as file:
                file.write(RUN)
            done = subprocess.run([blender, "--background", "--factory-startup", "--offline-mode", "--python", script, "--", pack, found, "flow_sim"],
                                  env={**os.environ, 'BLENDER_USER_RESOURCES': home}, timeout=600, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if "SIMBLEND CHECKED" not in done.stdout:
                print(done.stdout[-3000:])
                now['fault'] = "The check could not finish. The system console tells more"
                return
            with open(found, encoding="utf-8") as file:
                rows = json.load(file)
        path = os.path.join(goal, "SimBlend Accuracy Check.html")
        with open(path, "w", encoding="utf-8") as file:
            file.write(page(rows, version, time.strftime("%B %d, %Y at %I:%M %p")))
        now.update(rows=rows, path=path)
    except subprocess.TimeoutExpired:
        now['fault'] = "The check took more than 10 minutes, so it was stopped"
    except Exception as err:        # noqa: BLE001  the button must not wait for ever
        now['fault'] = f"{type(err).__name__}: {err}"
    finally:
        now['busy'] = False


def begin():
    import bpy

    from . import extend, updater
    if now['busy']:
        return
    now.update(busy=True, fault="", rows=None)
    goal = extend._place("proof")
    threading.Thread(target=_work, args=(bpy.app.binary_path, updater.OWN['version'], goal), daemon=True).start()

    def wait():
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()
        return 0.5 if now['busy'] else None
    bpy.app.timers.register(wait, first_interval=0.5, persistent=True)
