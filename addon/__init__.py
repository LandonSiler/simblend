# SPDX-License-Identifier: GPL-3.0-or-later
"""SimBlend: electricity, fluids and chemicals moving between meshes."""
import csv
import json
import math
import pathlib
import random
import textwrap
import time

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)
from mathutils import Matrix, Vector

from . import anchor, api, batteries, bench, bench_make, bench_nodes, bench_view, boards, brain, build, guide_text, check, chem_view, chemistry, components, display, examples, extend, extend_view, field, fix, geometry, grow, leads, live, loads, loads_view, look, matter, mend, \
    model, models, modules_view, nodes, pace, proof, packs, pin_label, scenery, scope, scope_view, updater, hover, slow, stepdown, styles, tags, guide, \
    workspace
from .pace import timed

ROLES = (
    ('NONE', "Not a Part", "This mesh takes no part in the network"),
    ('GENERATOR', "Generator", "Supplies a constant voltage, up to its current limit"),
    ('BATTERY', "Battery", "Stores energy as DC. Charges when the applied voltage is above its own"),
    ('CABLE', "Cable", "Conducts current. Its resistance comes from metal, length and diameter"),
    ('SWITCH', "Switch", "Opens or closes a circuit. Can be animated"),
    ('LOAD', "Electric Load", "Consumes power, such as a lamp, heater or machine"),
    ('SUPPLY', "Fluid Supply", "Endless fluid at a set pressure, such as a water main"),
    ('TANK', "Tank", "Holds fluid. Its size comes from the mesh"),
    ('PIPE', "Pipe", "Conveys fluid. Its pressure drop comes from length, inner diameter and wall"),
    ('PUMP', "Pump", "Raises pressure to move fluid in one direction"),
    ('VALVE', "Valve", "Throttles or shuts off the flow. Can be animated"),
    ('DRAIN', "Drain", "Discharges fluid through an orifice"),
    # Files store the place in this list, so new types go at the end.
    ('RESISTOR', "Resistor", "Limits current and dissipates power as heat"),
    ('CAPACITOR', "Capacitor", "Stores charge. Smooths a voltage when its Out side is free (connected to ground)"),
    ('INDUCTOR', "Inductor", "A coil that opposes changes in current"),
    ('DIODE', "Diode", "Conducts from anode (In) to cathode (Out) only. Turns AC into half waves of DC"),
    ('LED', "LED", "A light-emitting diode. Needs DC and a series resistor"),
    ('FUSE', "Fuse", "Overcurrent protection. Opens the circuit when the current stays above its rating"),
    ('RELAY', "Relay", "An electromagnetic switch that operates when its coil is energized"),
    ('MOTOR', "Motor", "Draws a high inrush current at startup, and less at speed"),
    ('SOLAR', "Solar Panel", "Supplies DC according to the sunlight and its area"),
    ('CONVERTER', "DC Converter", "Regulates one DC voltage to another, up (boost) or down (buck)"),
    ('INVERTER', "Inverter", "Converts DC into AC"),
    ('RECTIFIER', "Rectifier", "Converts AC into DC"),
    ('PWM', "PWM Switch", "Turns DC on and off thousands of times a second. The share of the time that it "
                          "is on sets the average voltage. An inductor or a resistor with a capacitor filters it"),
    ('SENSOR', "Sensor", "A simulated sensor. You set the measured value, and it outputs the voltage a real one would"),
    ('POTENTIOMETER', "Potentiometer", "An adjustable voltage divider. Its third terminal returns to the source"),
    ('TRANSISTOR', "Transistor", "A semiconductor switch. A small signal on its base or gate controls a large current"),
    ('BUZZER', "Buzzer", "Sounds while it has DC"),
    ('MCU', "Development Board", "An Arduino or ESP board on the breadboard, with a rule for each pin"),
    ('CELL', "Electrodes", "Two electrodes in a tank. Current drives reactions there, and two different metals give a voltage"),
)
FIELDS = {
    'GENERATOR': ("running", "power_type", "volts", "hertz", "wave_shape", "max_amps", "inner_ohms"),
    'BATTERY': ("technology", "volts", "fill", "battery_wh", "discharge_amps", "charge_amps",
                "battery_ohms", "unrealistic"),
    'CABLE': ("metal", "diameter", "length", "ohms", "rating", "unrealistic"),
    'SWITCH': ("closed",),
    'LOAD': ("running", "runs_on", "volts", "watts", "heats"),
    'SUPPLY': ("psi", "max_gpm", "celsius"),
    'TANK': ("capacity", "unrealistic", "fill", "gas_psi", "celsius", "sealed", "stirred", "insulated"),
    'PIPE': ("pipe_wall", "diameter", "length", "fittings", "rating",
             "unrealistic"),
    'PUMP': ("running", "axis", "psi", "max_gpm", "powered"),
    'VALVE': ("opened", "diameter"),
    'DRAIN': ("opening",),
    'RESISTOR': ("resistance", "max_watts", "heats", "axis", "unrealistic"),
    'CAPACITOR': ("capacitor_type", "microfarads", "rated_volts", "ripple_volts", "start_volts", "axis", "unrealistic"),
    'INDUCTOR': ("millihenries", "coil_ohms", "rating", "axis"),
    'DIODE': ("diode_type", "rating", "axis"),
    'LED': ("led_color", "led_amps", "led_count", "axis"),
    'FUSE': ("fuse_amps", "fuse_speed", "axis"),
    'RELAY': ("relay_rest", "coil_volts", "coil_watts", "rating", "axis"),
    'MOTOR': ("running", "motor_type", "volts", "watts", "motor_load", "efficiency", "spin_up", "unrealistic"),
    'SOLAR': ("use_world", "sunlight", "panel_watts", "panel_volts", "unrealistic"),
    'CONVERTER': ("running", "out_volts", "max_watts", "efficiency", "min_volts", "axis", "unrealistic"),
    'INVERTER': ("running", "ac_volts", "hertz", "wave_shape", "max_watts", "efficiency", "min_volts", "axis",
                 "unrealistic"),
    'RECTIFIER': ("rectifier_type", "smoothing", "diode_type", "rating", "axis"),
    'PWM': ("running", "duty", "khz", "diode_type", "rating", "axis"),
    'SENSOR': ("sensor_type", "degrees", "lux", "inches", "motion", "moisture", "watch", "span_gpm", "span_psi", "axis"),
    'POTENTIOMETER': ("position", "resistance", "axis"),
    'TRANSISTOR': ("transistor_type", "rating", "axis"),
    'BUZZER': ("volts", "watts"),
    'CELL': ("anode", "cathode", "watch", "watch_other", "plate_cm2", "gap_cm", "axis"),
    'MCU': (),
}
LABELS = {
    ('BATTERY', "fill"): "Charge (%)", ('TANK', "fill"): "Fill (%)",
    ('GENERATOR', "volts"): "Volts", ('LOAD', "volts"): "Rated Voltage (V)",
    ('LOAD', "watts"): "Rated Power (W)", ('PUMP', "volts"): "Motor Voltage (V)",
    ('CABLE', "diameter"): "Wire Diameter (mm)", ('PIPE', "diameter"): "Bore (mm)",
    ('BUZZER', "volts"): "Rated Voltage (V)", ('BUZZER', "watts"): "Rated Power (W)",
    ('RESISTOR', "max_watts"): "Rated Power (W)",
    ('CELL', "watch"): "Stands In",
    ('MOTOR', "volts"): "Rated Voltage (V)", ('MOTOR', "watts"): "Rated Power (W)",
    ('PUMP', "axis"): "Pushes Toward", 
    **{(role, "rating"): "Rating (A)" for role in ('INDUCTOR', 'DIODE', 'RELAY', 'RECTIFIER', 'PWM', 'TRANSISTOR')},
    ('CABLE', "rating"): "Rating (A)", ('PIPE', "rating"): "Rating (psi)",
    ('PUMP', "psi"): "Top Pressure (psi)", ('PUMP', "max_gpm"): "Top Flow (gpm)",
}
MEASURED = {'TANK', 'BATTERY', 'PIPE', 'CABLE'} | model.RATED
RESULTS = ("electric_field", "electric_carriers", "fluid_field", "fluid_carriers")


def _chosen(self, context):
    if self.role == 'BUZZER' and not self.is_property_set("volts"):
        self.volts, self.watts = 5.0, 0.15
    _changed(self, context)


def _changed(self, _context):
    """Something that the node editor shows was changed elsewhere."""
    nodes.schedule(survey=True)


ENDS = (('AUTO', "By Place", "Decided by where the meshes meet"),
        ('IN', "In", "The side that takes in"), ('OUT', "Out", "The side that gives out"),
        ('COIL', "Coil or Base", "The coil of a relay, or the base of a transistor"))


class FlowLink(bpy.types.PropertyGroup):
    target: PointerProperty(name="Part", type=bpy.types.Object, update=_changed)
    end: EnumProperty(name="This End", items=ENDS, default='AUTO')
    target_end: EnumProperty(name="Other End", items=ENDS, default='AUTO')


class FlowTie(bpy.types.PropertyGroup):
    """What one end of a cable or pipe follows, and the spot on it."""
    part: PointerProperty(type=bpy.types.Object)
    spot: FloatVectorProperty(size=3)


class FlowContent(bpy.types.PropertyGroup):
    name: StringProperty(name="Chemical", description="A formula such as NaCl, or any name")
    grams: FloatProperty(name="g/L", default=1.0, min=0.0, soft_max=100.0, precision=3,
                         description="Grams in each liter")


class FlowSource(bpy.types.PropertyGroup):
    chemical: StringProperty(name="Chemical", description="A formula such as NH3, or any name")
    amount: FloatProperty(name="Amount", default=1.0, precision=3,
                          description="Per hour. Below 0 takes it away")
    kind: EnumProperty(name="Per Hour", default='GRAMS', items=(
        ('GRAMS', "g/h", "Grams each hour"),
        ('PERCENT', "%/h", "Percent of what is there, each hour")))


class FlowReaction(bpy.types.PropertyGroup):
    use: BoolProperty(name="Use", default=True)
    equation: StringProperty(name="Equation", default="A + B -> C",
                             description="For example: HCl + NaOH -> NaCl + H2O")
    rate: FloatProperty(name="Rate", default=1.0, min=0.0, soft_max=100.0, precision=4,
                        description="Speed constant, for amounts in mol/L and time in seconds")
    instant: BoolProperty(name="Instant", default=False,
                          description="React as soon as the chemicals meet")


CONNECT = (('TOUCH', "Touching", "Meshes that touch or overlap connect"),
           ('LINKS', "Chosen Links", "Only the connections you add yourself"),
           ('BOTH', "Both", "Touching meshes and the links you add"))


KINDS = (('DC', "DC", "Direct current: always the same way"),
         ('AC', "AC", "Alternating current. Voltage and current are RMS values"))


def _rated(self):
    if not self.max_watts:
        return self.panel_most
    return self.max_watts if self.unrealistic or not self.panel_most else min(self.max_watts, self.panel_most)


def _rate(self, watts):
    # At the top it follows the size again. 0 already means that, so the least is a trace.
    full = self.panel_most and watts >= self.panel_most * 0.9995 and not (self.unrealistic and watts > self.panel_most * 1.0005)
    self.max_watts = 0.0 if full else max(watts, 0.001)


class FlowPart(bpy.types.PropertyGroup):
    role: EnumProperty(name="Type", items=ROLES, default='NONE', update=_chosen)
    connect: EnumProperty(name="Connect By", default='SCENE', update=_changed, items=(
        ('SCENE', "Network Setting", "Use the setting of the whole network"),) + CONNECT)
    links: CollectionProperty(type=FlowLink)
    cuts: CollectionProperty(type=FlowLink, description="Touching parts that must not connect")
    tie_a: PointerProperty(type=FlowTie)
    tie_b: PointerProperty(type=FlowTie)
    contents: CollectionProperty(type=FlowContent)
    running: BoolProperty(name="Running", default=True)
    volts: FloatProperty(name="Voltage (V)", default=120.0, min=0.1, soft_max=1000.0)
    max_amps: FloatProperty(name="Current Limit (A)", default=100.0, min=0.001)
    inner_ohms: FloatProperty(name="Inner Resistance (ohm)", default=0.05, min=0.0001,
                              precision=4)
    watts: FloatProperty(name="Power (W)", default=100.0, min=0.01)
    watts_set: BoolProperty(name="Set Motor Power", default=False,
                            description="Otherwise worked out from pressure and flow, "
                                        "at 65% efficiency")
    technology: EnumProperty(name="Technology", items=batteries.ITEMS, default='LFP')
    battery_wh: FloatProperty(name="Capacity (Wh)", default=0.0, min=0.0,
                              description="0 works it out from the mesh size and technology")
    discharge_amps: FloatProperty(name="Max Discharge (A)", default=0.0, min=0.0,
                                  description="0 works it out from capacity and technology")
    charge_amps: FloatProperty(name="Max Charge (A)", default=0.0, min=0.0,
                               description="0 works it out from capacity and technology")
    battery_ohms: FloatProperty(name="Inner Resistance (ohm)", default=0.0, min=0.0, precision=4,
                                description="0 works it out from capacity and technology")
    own_density: FloatProperty(name="Energy (Wh/L)", default=200.0, min=0.001)
    own_charge: FloatProperty(name="Charge Rate (C)", default=0.5, min=0.001,
                              description="1 C fills it in an hour")
    own_discharge: FloatProperty(name="Discharge Rate (C)", default=1.0, min=0.001,
                                 description="1 C empties it in an hour")
    own_efficiency: FloatProperty(name="Efficiency", default=90.0, min=1.0, max=100.0,
                                  subtype='PERCENTAGE',
                                  description="Share of the charge that you get back")
    own_again: BoolProperty(name="Rechargeable", default=True)
    own_full: FloatProperty(name="Full At", default=120.0, min=100.0, max=200.0, subtype='PERCENTAGE',
                            description="Its charge voltage, as a share of its rated voltage")
    unrealistic: BoolProperty(name="Unrealistic Amounts", default=False,
                              description="Allow more than the size of the mesh can hold or carry")
    measured: StringProperty()
    fill: FloatProperty(name="Fill", default=50.0, min=0.0, max=100.0, subtype='PERCENTAGE',
                        description="Level at the start")
    metal: EnumProperty(name="Metal", default='COPPER', items=(
        ('COPPER', "Copper", ""), ('ALUMINIUM', "Aluminum", ""), ('GOLD', "Gold", ""),
        ('SILVER', "Silver", ""), ('IRON', "Iron", ""), ('STEEL', "Steel", ""),
        ('CUSTOM', "Custom", "Set the resistivity yourself")))
    resistivity: FloatProperty(name="Resistivity (1e-8 ohm m)", default=1.72, min=0.0001)
    ohms: FloatProperty(name="Set Resistance", default=0.0, min=0.0, precision=4,
                        description="Total resistance. 0 works it out")
    diameter: FloatProperty(name="Diameter (mm)", default=0.0, min=0.0,
                            description="Inside size. 0 measures the mesh")
    length: FloatProperty(name="Length (m)", default=0.0, min=0.0,
                          description="0 measures the mesh")
    rating: FloatProperty(name="Rating", default=0.0, min=0.0,
                          description="Warn above this. 0 judges a cable by its "
                                      "thickness, and sets no limit for a pipe")
    closed: BoolProperty(name="Closed", default=True, description="Closed lets current through")
    psi: FloatProperty(name="Pressure (psi)", default=50.0, min=0.01)
    max_gpm: FloatProperty(name="Max Flow (gpm)", default=100.0, min=0.001)
    capacity: FloatProperty(name="Capacity (gal)", default=0.0, min=0.0,
                            description="US gallons. 0 measures the mesh, which is also the most "
                                        "it holds unless Unrealistic Amounts is on")
    gas_psi: FloatProperty(name="Gas Pressure (psi)", default=0.0, min=0.0,
                           description="Steady pressure above the fluid. 0 is open to the air")
    pipe_wall: EnumProperty(name="Wall", default='PLASTIC', items=(
        ('PLASTIC', "Plastic", ""), ('COPPER', "Copper", ""), ('STEEL', "Steel", ""),
        ('IRON', "Cast Iron", ""), ('CONCRETE', "Concrete", "")))
    fittings: FloatProperty(name="Bends and Fittings (K)", default=1.0, min=0.0,
                            description="Extra loss. An elbow adds about 0.5 to 1")
    axis: EnumProperty(name="Out Side", default='+X', update=_changed,
                       items=[(k, k, "Local direction from the In side to the Out side")
                              for k in model.AXES])
    power_type: EnumProperty(name="Power", default='DC', items=KINDS, update=_changed)
    hertz: FloatProperty(name="Frequency (Hz)", default=60.0, min=0.1, soft_max=1000.0,
                         description="Full waves in each second. Mains are 60 Hz in America "
                                     "and 50 Hz in Europe")
    wave_shape: EnumProperty(name="Wave", default='SINE', items=(
        ('SINE', "Sine", "Like the mains"),
        ('MODIFIED', "Modified Sine", "Steps with a rest in between, as from cheap inverters"),
        ('SQUARE', "Square", "Alternates between the positive and negative peak")))
    runs_on: EnumProperty(name="Runs On", default='ANY', update=_changed, items=(
        ('ANY', "Any", "Works on both, such as a heater or a plain bulb"),) + KINDS)
    motor_type: EnumProperty(name="Runs On", default='DC', items=KINDS, update=_changed)
    resistance: FloatProperty(name="Resistance (ohm)", default=100.0, min=0.0001, precision=3)
    capacitor_type: EnumProperty(name="Kind", default='ELECTROLYTIC', update=_changed,
                                 items=components.items(components.CAPACITORS, lambda row:
                                                        f"Holds about {row[1] / 1000:g} J per cm3"))
    microfarads: FloatProperty(name="Capacitance (uF)", default=10000.0, min=0.0001, precision=2,
                               description="1,000,000 uF is one farad")
    rated_volts: FloatProperty(name="Rated Voltage (V)", default=200.0, min=0.1,
                               description="A higher rating leaves room for less capacitance")
    ripple_volts: FloatProperty(name="Most Ripple (V)", default=0.0, min=0.0, precision=3,
                                description="Largest ripple or noise to accept here, from the lowest to the "
                                            "highest point. The oscilloscope draws it, and the circuit check "
                                            "warns above it. 0 accepts any")
    duty: FloatProperty(name="On Time", default=50.0, min=0.0, max=100.0, subtype='PERCENTAGE', precision=2,
                        description="Share of the time that it is on. Can be animated")
    khz: FloatProperty(name="Frequency (kHz)", default=20.0, min=0.01, soft_max=1000.0,
                       description="Thousands of pulses in each second. Faster pulses need a smaller "
                                   "capacitor or inductor")
    sensor_type: EnumProperty(name="Senses", default='TEMPERATURE', update=_changed, items=[
        (key, kind.label, kind.text) for key, kind in components.SENSORS.items()])
    degrees: FloatProperty(name="Temperature (F)", default=72.0, min=-40.0, max=257.0,
                           description="What the sensor feels. Can be animated")
    lux: FloatProperty(name="Light (lux)", default=300.0, min=0.0, soft_max=2000.0, max=100000.0,
                       description="10 is dusk, 300 a lit room and 10,000 daylight. Can be animated")
    inches: FloatProperty(name="Distance (in)", default=12.0, min=0.0, soft_max=40.0,
                          description="How far away the thing in front of it is. Can be animated")
    motion: BoolProperty(name="Something Moves", default=False, description="Can be animated")
    moisture: FloatProperty(name="Moisture", default=40.0, min=0.0, max=100.0, subtype='PERCENTAGE',
                            description="0% is dry soil and 100% is water. Can be animated")
    watch: PointerProperty(name="Watches", type=bpy.types.Object, update=_changed,
                           poll=lambda self, obj: leads.reads('LEVEL' if self.role == 'CELL' else self.sensor_type, obj),
                           description="The tank or pipe that it looks at. Empty takes the closest one")
    watch_other: PointerProperty(name="Out Side In", type=bpy.types.Object, update=_changed, poll=lambda self, obj: leads.reads('LEVEL', obj),
                                 description="Put the Out electrode in a second tank. A salt bridge joins the two. Empty keeps both in one tank")
    anode: EnumProperty(name="In Electrode", default='CARBON', items=[(k, v[0], v[4]) for k, v in matter.ELECTRODES.items()])
    cathode: EnumProperty(name="Out Electrode", default='CARBON', items=[(k, v[0], v[4]) for k, v in matter.ELECTRODES.items()])
    plate_cm2: FloatProperty(name="Electrode Area (cm2)", default=100.0, min=0.01, description="Surface of each electrode in the liquid")
    gap_cm: FloatProperty(name="Gap (cm)", default=2.0, min=0.05, description="Distance between the electrodes")
    heats: PointerProperty(name="Heats", type=bpy.types.Object, update=_changed, poll=lambda self, obj: leads.reads('LEVEL', obj),
                           description="The tank that all of its heat goes into. A part that sits inside a tank heats it by itself")
    celsius: FloatProperty(name="Temperature (C)", default=20.0, min=0.0, max=100.0, precision=1,
                           description="Of the liquid at the start, or as it is supplied. 20 C is 68 F")
    sealed: BoolProperty(name="Closed Lid", default=False,
                         description="Keep gas in, so that it builds up pressure. Otherwise it leaves into the air")
    stirred: BoolProperty(name="Stirred", default=False, description="Trades gas with the air faster and keeps solids afloat")
    insulated: BoolProperty(name="Insulated", default=False, description="Lose no heat to the room, which is at 20 C (68 F)")
    span_gpm: FloatProperty(name="Reads Up To (gpm)", default=10.0, min=0.01, description="Full-scale flow rate, at its highest output")
    span_psi: FloatProperty(name="Reads Up To (psi)", default=30.0, min=0.1, description="Full-scale pressure, at its highest output")
    position: FloatProperty(name="Turned", default=50.0, min=0.0, max=100.0, subtype='PERCENTAGE',
                            description="Wiper position. Can be animated")
    transistor_type: EnumProperty(name="Kind", default='MOSFET', update=_changed, items=(
        ('NPN', "NPN", "Passes up to 100 times the current that goes into its base. Needs a resistor before "
                       "the base"),
        ('MOSFET', "MOSFET", "Opens fully at about 4 V on its gate and takes no current there")))
    start_volts: FloatProperty(name="Initial Voltage (V)", default=0.0)
    millihenries: FloatProperty(name="Inductance (mH)", default=100.0, min=0.0001, precision=3)
    coil_ohms: FloatProperty(name="Wire Resistance (ohm)", default=0.5, min=0.0001, precision=3)
    diode_type: EnumProperty(name="Diodes", default='SILICON', items=components.items(
        components.DIODES, lambda row: f"Loses about {row[1]:g} V"))
    led_color: EnumProperty(name="Color", default='WHITE', items=components.items(
        components.LEDS, lambda row: f"Needs about {row[1]:g} V"))
    led_amps: FloatProperty(name="Rated Current (A)", default=0.02, min=0.0001, precision=3)
    led_count: IntProperty(name="LEDs in a Row", default=1, min=1, soft_max=100,
                           description="LEDs in series. Their forward voltages add up")
    fuse_amps: FloatProperty(name="Rated Current (A)", default=10.0, min=0.001)
    fuse_speed: EnumProperty(name="Speed", default='FAST', items=components.items(
        components.FUSES, lambda row: f"Warms up in about {row[1]:g} s"))
    relay_rest: EnumProperty(name="At Rest", default='OPEN', items=(
        ('OPEN', "Open", "Normally open (NO). Energizing the coil closes it"),
        ('CLOSED', "Closed", "Normally closed (NC). Energizing the coil opens it")))
    coil_volts: FloatProperty(name="Coil Voltage (V)", default=12.0, min=0.1)
    coil_watts: FloatProperty(name="Coil Power (W)", default=1.0, min=0.001)
    efficiency: FloatProperty(name="Efficiency", default=90.0, min=1.0, max=99.9, subtype='PERCENTAGE')
    motor_load: FloatProperty(name="Load", default=100.0, min=0.0, soft_max=200.0, subtype='PERCENTAGE',
                              description="How hard the machine is to turn. Can be animated")
    spin_up: FloatProperty(name="Spin-Up Time (s)", default=1.0, min=0.001,
                           description="Time to reach full speed at the rated push, without a load")
    sunlight: FloatProperty(name="Sunlight", default=100.0, min=0.0, soft_max=100.0, max=1000.0,
                            subtype='PERCENTAGE',
                            description="100% is full sun, 1000 W on each square metre. A panel can't use more. Can be animated")
    use_world: BoolProperty(name="Use World", default=False, update=_changed,
                            description="Add up the light that lamps and the background of the scene throw on this panel, "
                                        "with its angle and with shadows, in place of the Sunlight setting")
    panel_volts: FloatProperty(name="Max Power Voltage (V)", default=36.0, min=0.1)
    max_watts: FloatProperty(name="Power Rating (W)", default=0.0, min=0.0,
                             description="0 works it out from the mesh size")
    panel_most: FloatProperty()         # watts that the size of a panel allows, as last measured
    panel_watts: FloatProperty(name="Rated Power (W)", min=0.0, precision=1, step=100, options=set(),
                               get=_rated, set=_rate,
                               description="What the panel gives in full sun. Its size sets the most, and you can turn it "
                                           "down from there. Unrealistic Amounts lets it go higher")
    out_volts: FloatProperty(name="Output Voltage (V)", default=12.0, min=0.1)
    ac_volts: FloatProperty(name="Output Voltage (RMS)", default=120.0, min=0.1)
    min_volts: FloatProperty(name="Min Input Voltage (V)", default=0.0, min=0.0,
                             description="Takes less power rather than pull its source below this. "
                                         "0 suits it to the source, and keeps solar panels at their best")
    rectifier_type: EnumProperty(name="Uses", default='FULL', items=(
        ('FULL', "Full Wave", "A bridge of four diodes uses both halves of each wave"),
        ('HALF', "Half Wave", "One diode uses only the upper half")))
    smoothing: FloatProperty(name="Smoothing (uF)", default=1000.0, min=0.0,
                             description="A capacitor inside that fills the gaps between waves. "
                                         "0 leaves the bare humps")
    powered: BoolProperty(name="Needs Electricity", default=False, update=_changed,
                          description="Runs only when a cable or battery feeds it")
    behavior: StringProperty(name="Extension", description="What a pack adds to this tank")
    sources: CollectionProperty(type=FlowSource)
    opened: FloatProperty(name="Open", default=100.0, min=0.0, max=100.0, subtype='PERCENTAGE')
    opening: FloatProperty(name="Hole Diameter (mm)", default=25.0, min=0.1)


def _redraw(_self, context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _shown(self, _context):
    old = self.electric_carriers
    if old and old.get('flow_kind') == 'CARRIERS':      # calculated before version 0.7.0
        build.set_shown(old, self.show_particles)
        build.set_shown(self.electric_field, self.show_field)
    look.show(self)


def _look(self, _context):
    look.show(self.id_data.flow_net)


def _paint(self, _context):
    net = self.id_data.flow_net
    for field in (net.electric_field, net.fluid_field):
        if field and 'flow_table' in field:
            display.paint(field, net)
    live.repaint(self.id_data)


def _show_colors(now):
    if now.tint > 0.75:
        now.tint = 0.0      # the style's own color would hide the choice


def _paint_fluid(self, context):
    if self.fluid_carriers:
        _show_colors(self.look)
    _paint(self, context)


def _paint_power(self, context):
    if self.electric_carriers:
        if self.electric_color != 'SIGNAL':
            _show_colors(self.power_look)
        look.show(self)
    _paint(self, context)


class FlowChemical(bpy.types.PropertyGroup):
    name: StringProperty(name="Chemical")
    color: FloatVectorProperty(name="Color", subtype='COLOR', size=3, min=0, max=1,
                               default=(0.8, 0.3, 0.6), update=_paint)


def _shells(self, context):
    if any(getattr(self, name) for name in RESULTS):
        for obj in model.parts_in(context.scene):
            build.show_shell(obj, self.see_through)


def _amount(name, key, high, text="", low=0.0, usual=None):
    return FloatProperty(name=name, description=text, default=look.DEFAULTS[key], min=low,
                         max=high, soft_max=usual or high, precision=2, update=_look)


def domain_of(now):
    """Whether a look belongs to the fluid or to the electricity."""
    return 'ELECTRIC' if now.path_from_id().endswith("power_look") else 'FLUID'


def _gallery(self, _context):
    return styles.gallery(domain_of(self))


def _shown_style(self):
    domain = domain_of(self)
    names = [item[0] for item in styles.gallery(domain)]
    return names.index(self.style if self.style in names else styles.picture(self.style, domain))


def _pick_style(self, index):
    use_style(self, styles.gallery(domain_of(self))[index][0])


class FlowLook(bpy.types.PropertyGroup):
    """How the fluid or the electricity is drawn. Every setting works at once, without calculating again."""
    style: StringProperty(name="Style", default="Particles")
    gallery: EnumProperty(name="Style", description="Click to pick a look from the pictures",
                          items=_gallery, get=_shown_style, set=_pick_style)
    contents: EnumProperty(name="Inside Parts", default='DOTS', update=_look, items=(
        ('NONE', "Nothing", "", 'X', 0),
        ('DOTS', "Dots", "Loose drops that drift", 'OUTLINER_OB_POINTCLOUD', 1),
        ('LIQUID', "Liquid", "A body of fluid with a moving surface", 'MATFLUID', 2),
        ('BLOCKS', "Blocks", "Stacked cubes", 'MESH_CUBE', 3)))
    movers: EnumProperty(name="Moving Pieces", default='STREAKS', update=_look, items=(
        ('NONE', "Nothing", "", 'X', 0),
        ('STREAKS', "Streaks", "Longer where the flow is faster", 'OUTLINER_OB_CURVES', 1),
        ('ARROWS', "Arrows", "Point the way the fluid goes", 'FORWARD', 2),
        ('BLOCKS', "Blocks", "Tumbling cubes", 'MESH_CUBE', 3),
        ('BUBBLES', "Bubbles", "Round drops", 'MESH_UVSPHERE', 4),
        ('LIGHTNING', "Lightning", "Arcs that jump along the cables", 'OUTLINER_OB_FORCE_FIELD', 5),
        ('WAVES', "Waves", "Strands that swing like alternating current", 'FORCE_HARMONIC', 6)))
    speed: _amount("Animation Speed", 'speed', 10.0, "For looks only. Does not change any number", usual=3.0)
    amount: _amount("Pieces", 'amount', float(look.MOST), "How many moving pieces to show")
    size: _amount("Piece Size", 'size', 10.0, low=0.05, usual=5.0)
    length: _amount("Streak Length", 'length', 40.0, usual=20.0)
    dot_size: _amount("Dot Size", 'dot_size', 10.0, low=0.05, usual=5.0)
    drift: _amount("Drift", 'drift', 2.0, "How far the dots wander")
    waves: _amount("Waves", 'waves', 2.0, "Higher in tanks with more flow through them")
    bubbles: _amount("Rising Bubbles", 'bubbles', 1.0)
    foam: _amount("Bright Surface", 'foam', 1.0)
    pulse: _amount("Pulses", 'pulse', 3.0, "Bright bands that travel along the pipes")
    pulse_spacing: _amount("Pulse Spacing", 'pulse_spacing', 50.0, "In pipe widths", low=0.5, usual=15.0)
    swell: _amount("Pulse Swell", 'swell', 0.5, "How much the fluid bulges at each pulse. "
                                                "Large values can reach through the pipe wall")
    tint: _amount("Own Color", 'tint', 1.0, "0 shows the calculated colors, 1 only your color")
    tint_color: FloatVectorProperty(name="Color", subtype='COLOR', size=3, min=0, max=1,
                                    default=look.DEFAULTS['tint_color'], update=_look)
    opacity: _amount("Opacity", 'opacity', 1.0)
    gloss: _amount("Gloss", 'gloss', 1.0)
    glow: _amount("Glow", 'glow', 10.0, usual=2.0)
    piece_opacity: _amount("Piece Opacity", 'piece_opacity', 1.0)
    piece_glow: _amount("Piece Glow", 'piece_glow', 10.0, usual=3.0)
    softness: _amount("Soft Edges", 'softness', 1.0)
    reach: _amount("Reach", 'reach', 10.0, "How far lightning and waves swing out, in cable widths",
                   usual=4.0)
    photons: _amount("Light on Panels", 'photons', 3.0, "Pieces of light that rain on solar panels. In full sun all of them "
                     "show, and at 2% of it 2%", usual=2.0)
    heat: _amount("Radiant Heat", 'heat', 5.0, "How strongly hot resistors glow and radiate", usual=2.0)
    aura: _amount("Aura", 'aura', 5.0, "A glow around machines, stronger with more current",
                  usual=2.0)


def _live(self, context):
    if not live.quiet():
        clear(context)


def _length(net):
    render = net.id_data.render
    return net.frames * render.fps_base / render.fps


def _set_length(net, seconds):
    render = net.id_data.render
    net.frames = max(round(seconds * render.fps / render.fps_base), 2)


class FlowNet(bpy.types.PropertyGroup):
    live: BoolProperty(name="Live", default=True, update=_live,
                       description="Run by itself while the timeline plays. Changes take effect at the "
                                   "current frame. When off, press Calculate instead")
    live_accuracy: EnumProperty(name="Live Accuracy", default='BALANCED', items=(
        ('FAST', "Fast", "One step per frame, for large networks"),
        ('BALANCED', "Balanced", "Two steps per frame"),
        ('PRECISE', "Precise", "Eight steps per frame, for fast changes")))
    run_length: EnumProperty(name="Run Length", default='ENDLESS', items=(
        ('ENDLESS', "Endless", "The simulation goes on for as long as it plays. When playback loops, it carries on from where it is"),
        ('TIMELINE', "Timeline", "Starts over whenever playback loops, so each round is the same"),
        ('FIT', "Fit Program", "Runs the programs of the boards ahead, and sets the end of the timeline to where they end")))
    fit_most: FloatProperty(name="At Most", default=30.0, min=1.0, soft_max=600.0, subtype='TIME_ABSOLUTE', unit='TIME_ABSOLUTE',
                            description="Length of the timeline in seconds of playback, for programs that never end")
    memory: IntProperty(name="Memory (MB)", default=500, min=20, soft_max=8000,
                        description="How much the frames of Live may take. When it is full the oldest are dropped, "
                                    "and worked out again if you go back to them. None of it is saved in the file")
    record_inputs: BoolProperty(name="Remember Presses", default=True,
                                description="Unless the run is endless, a press of a button during playback becomes a keyframe, so that the "
                                            "next round and a render do the same. Move or delete them in the Timeline like all keyframes")
    length: FloatProperty(name="Length", min=0.05, soft_max=300.0, get=_length, set=_set_length, subtype='TIME_ABSOLUTE', unit='TIME_ABSOLUTE',
                          description="Seconds of playback that Calculate works out")
    look: PointerProperty(type=FlowLook)
    scope: PointerProperty(type=scope.FlowScope)
    tags: PointerProperty(type=tags.FlowTags)
    power_look: PointerProperty(type=FlowLook)
    look_page: EnumProperty(name="Style Of", default='FLUID', items=(
        ('FLUID', "Fluid", "How fluid looks in tanks and pipes", 'MATFLUID', 0),
        ('ELECTRIC', "Electricity", "How power looks in batteries, cables and machines",
         'OUTLINER_OB_FORCE_FIELD', 1)))
    tree: PointerProperty(type=bpy.types.NodeTree)
    connect: EnumProperty(name="Connect By", items=CONNECT, default='BOTH', update=_changed)
    suggest: BoolProperty(name="Suggest Fixes", default=True,
                          description="Try out fixes for what the circuit check finds, and offer the ones that work")
    mend: BoolProperty(name="Cables Reconnect", default=True,
                       description="When a part in the middle of a way is deleted, its cable or pipe goes on to the next "
                                   "part in the node chart. Undo brings back both")
    follow: BoolProperty(name="Cables Follow Parts", default=True,
                         description="Keep the ends of cables and pipes on the parts that they touch when those "
                                     "move. Their length changes along")
    touch_distance: FloatProperty(name="Touch Distance", default=0.01, min=0.0001, precision=4,
                                  subtype='DISTANCE',
                                  description="Meshes closer than this count as touching")
    contact_ohms: FloatProperty(name="Contact Resistance (ohm)", default=0.001, min=1e-6,
                                precision=4, description="Lost at each electric connection")
    frame_start: IntProperty(name="Start Frame", default=1)
    frames: IntProperty(name="Length", default=200, min=2, max=1000000, soft_max=5000)
    time_scale: FloatProperty(name="Seconds per Second", default=1.0, min=0.001,
                              soft_max=604800.0,
                              description="Simulated seconds in each second of playback. "
                                          "60 shows a minute every second, 86400 shows a day")
    detail: EnumProperty(name="Detail", default='MEDIUM', items=(
        ('LOW', "Low", "Fewer dots and moving pieces, for slow computers and large networks"),
        ('MEDIUM', "Medium", ""), ('HIGH', "High", "More dots and moving pieces")))
    substeps: IntProperty(name="Steps per Frame", default=2, min=1, max=50,
                          description="More steps follow fast changes more closely")
    chem_steps: IntProperty(name="Chemistry Steps", default=10, min=1, max=1000,
                            description="Most chemistry steps inside each step. "
                                        "Fast flow over long times needs more")
    color_chemical: StringProperty(name="Chemical", default="NaCl", update=_paint)
    liquid: EnumProperty(name="Fluid", default='WATER', items=(
        ('WATER', "Water", "At 20 C"), ('SEAWATER', "Sea Water", ""),
        ('GLYCOL', "Glycol Mix", "Half glycol, half water"), ('OIL', "Light Oil", ""),
        ('HONEY', "Honey", ""), ('CUSTOM', "Custom", "")))
    density: FloatProperty(name="Density (kg/m3)", default=1000.0, min=1.0)
    viscosity: FloatProperty(name="Viscosity (Pa s)", default=0.001, min=1e-6, precision=5)
    reactions: CollectionProperty(type=FlowReaction)
    chem_library: BoolProperty(name="Chemistry Library", default=True,
                               description="Work out pH, solids, gases, heat and all known reactions by themselves. "
                                           "Off, only the reactions in your own list run")
    chemicals: CollectionProperty(type=FlowChemical)
    electric_color: EnumProperty(name="Electricity", default='SIGNAL', update=_paint_power, items=(
        ('POTENTIAL', "Volts", ""), ('FLOW', "Amps", ""), ('LOSS', "Watts Lost", ""),
        ('SIGNAL', "Signals", "A new color after every component that changes the electricity. The oscilloscope "
                              "draws each signal in the same color")))
    fluid_color: EnumProperty(name="Fluid", default='POTENTIAL', update=_paint_fluid, items=(
        ('POTENTIAL', "Pressure", ""), ('FLOW', "Flow", ""), ('LOSS', "Watts Lost", ""),
        ('MIXTURE', "Mixture", "Blend the colors of the chemicals"),
        ('CHEMICAL', "One Chemical", "Show how much there is of one chemical"),
        ('NATURAL', "True Colors", "The color that the liquid really has, with clouds, solids on the bottom and bubbles"),
        ('PH', "pH", "Red in acids, green when neutral, violet in bases"),
        ('WARMTH', "Temperature", "Blue at 0 C over green to red at 100 C")))
    particles: IntProperty(name="Particles", default=700, min=0, max=20000)
    show_field: BoolProperty(name="Show Contents", default=True, update=_shown)
    show_particles: BoolProperty(name="Show Particles", default=True, update=_shown)
    see_through: BoolProperty(name="See-Through Parts", default=True, update=_shells,
                              description="Their own materials come back when this is off")
    slow: BoolProperty(name="Slow Motion", default=False, options={'SKIP_SAVE'}, update=_changed)
    slow_seconds: FloatProperty(name="Seconds per Cycle", default=4.0, min=0.2, max=600.0, soft_max=30.0,
                                description="How long one pulse or wave takes in slow motion")
    slow_frame: IntProperty()
    slow_played: BoolProperty()
    show_ground: BoolProperty(name="Show Ground", default=True,
                              description="Draw a ground symbol where a terminal returns to the source, "
                                          "with the current that returns through it")
    full_sun: FloatProperty(name="Full Sun", default=1.0, min=0.001, soft_max=1000.0,
                            description="Strength of a Sun lamp that counts as full sun for panels that use the world")
    charge_bar: BoolProperty(name="Charge Bar", default=True, update=_redraw,
                             description="A bar beside every battery and capacitor that fills and empties with its charge")
    charge_text: BoolProperty(name="Charge in Label", default=True, update=_redraw,
                              description="Put the charge first in the label of a battery or capacitor")
    charge_model: BoolProperty(name="Fill the Model", default=True, update=_shown,
                               description="Fill the model itself up to its charge, green when full and red when almost empty")
    show_labels: BoolProperty(name="Show Numbers", default=True,
                              description="Write the live values next to each part")
    electric_field: PointerProperty(type=bpy.types.Object)
    electric_carriers: PointerProperty(type=bpy.types.Object)
    fluid_field: PointerProperty(type=bpy.types.Object)
    fluid_carriers: PointerProperty(type=bpy.types.Object)
    summary: StringProperty()
    warnings: StringProperty()


def add_starters(net):
    """Add the starter reactions that are not in the list yet."""
    have = {r.equation for r in net.reactions}
    for equation, rate, instant in chemistry.STARTERS:
        if equation not in have:
            item = net.reactions.add()
            item.equation, item.rate, item.instant = equation, rate, instant


def add_colors(net, names):
    for k, name in enumerate(names):
        if name not in net.chemicals and name[0] != '~':
            item = net.chemicals.add()
            item.name = name
            shade = (0.15 + 0.8 * ((k * 0.62 + d * 0.37) % 1.0) for d in range(3))
            item.color = packs.color(name) or chemistry.COLORS.get(name) or (matter.color(name) if '~C' in names else tuple(shade))


def clear(context):
    net = context.scene.flow_net
    live.drop()
    for name in RESULTS:
        build.remove_result(getattr(net, name))
        setattr(net, name, None)
    for obj in context.scene.objects:
        if 'flow_shell' in obj:
            build.show_shell(obj, False)
    net.summary = net.warnings = ""


def measure(obj, shape, unit):
    """Note on the part what its mesh can hold."""
    part = obj.flow_part
    if part.role == 'BATTERY':
        text = batteries.Limits(part, shape.bulk() * unit ** 3 * 1000).text()
    elif part.role in model.RATED:
        rating = components.Rating(part, part.role, shape, unit)
        text = rating.text
        if part.role == 'SOLAR' and abs(part.panel_most - rating.most) > 1e-4 * rating.most:
            part.panel_most = rating.most
    elif part.role in {'PIPE', 'CABLE'}:
        path = geometry.tube(shape)[0]
        hold, flow, conduct = (x * unit for x in geometry.bore(shape))
        length = float(geometry.path_lengths(path)[-1]) * unit
        text = f"Mesh is {length:.3g} m long, "
        if part.role == 'PIPE':
            size = math.pi * hold ** 2 / 4 * length
            text += (f"flows like a {flow * 1000:.3g} mm bore, "
                              f"holds {batteries.short(size / model.GALLON)} gal")
        else:
            rho = part.resistivity * 1e-8 if part.metal == 'CUSTOM' else \
                model.RESISTIVITY[part.metal]
            wide = min(part.diameter / 1000, hold) if part.diameter and not part.unrealistic \
                else part.diameter / 1000 or conduct
            text += (f"{wide * 1000:.3g} mm wire, safe to about "
                              f"{batteries.short(model.safe_amps(math.pi * wide ** 2 / 4, rho))} A")
    else:
        size = shape.room()[0] * unit ** 3
        text = f"Mesh holds {batteries.short(size / model.GALLON)} gal ({batteries.short(size * 1000)} L)"
    if part.measured != text:
        part.measured = text


def run(context):
    """Simulate the scene's network and replace the previous result."""
    net, wm = context.scene.flow_net, context.window_manager
    began = time.perf_counter()
    brain.prepare(context.scene)
    sim = model.Simulation(context)
    wm.progress_begin(0, 100)
    try:
        sim.run(lambda f: wm.progress_update(int(f * 95)))
    finally:
        wm.progress_end()
    clear(context)
    live.set_live(net, False)
    add_colors(net, sim.mix.names)
    for domain, key in (('ELECTRIC', "electric"), ('FLUID', "fluid")):
        field, carriers = display.bake(sim, domain, context.scene)
        setattr(net, f"{key}_field", field)
        setattr(net, f"{key}_carriers", carriers)
    look.show(net)
    if bool(net.electric_carriers) != bool(net.fluid_carriers):
        net.look_page = 'ELECTRIC' if net.electric_carriers else 'FLUID'
    for obj in model.parts_in(context.scene):
        build.show_shell(obj, net.see_through)
    for part in (p for d in sim.parts.values() for p in d.values()):
        if part.role in MEASURED and not part.bench:
            measure(part.obj, part.shape, sim.unit)
    joints = len({(a.obj.name, i, b.obj.name, j) for js in sim.joints.values()
                  for a, i, b, j in js})
    net.summary = (f"{len(model.parts_in(context.scene))} parts, {joints} connections, "
                   f"{sim.step_seconds * net.frames:,.0f} s simulated "
                   f"in {time.perf_counter() - began:.1f} s")
    net.warnings = "\n".join(dict.fromkeys(sim.notes))
    traces = net.scope.traces
    for k in reversed(range(len(traces))):      # their parts were deleted
        if traces[k].part is None or traces[k].part.name not in context.scene.objects:
            traces.remove(k)
    if net.scope.view == 'CLOSE':
        net.scope.view = 'ROLL'
    if any((p.hertz or p.role == 'PWM') and not p.off for p in sim.parts['ELECTRIC'].values()) and net.electric_field:
        scope.capture(context, context.scene.frame_current)
        net.scope.view = 'CLOSE'
    return sim


def finish(op, context):
    try:
        run(context)
        nodes.refresh(context.scene, True)
    except ValueError as err:
        op.report({'ERROR'}, str(err))
        return {'CANCELLED'}
    if context.screen:
        live.show_colors(context.screen)
    net = context.scene.flow_net
    if net.warnings:
        op.report({'WARNING'}, ". ".join(f"{name} {text}".strip() for _serious, name, text in check.rows(net)))
    else:
        op.report({'INFO'}, f"{net.summary}. Press Space to play")
    return {'FINISHED'}


class ObjectMode:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'


def part_object(context):
    """The object that a panel or menu was drawn for, or the active one."""
    found = getattr(context, "flow_object", None)
    space = context.space_data
    if found is None and space and space.type == 'NODE_EDITOR' and space.tree_type == nodes.TREE:
        tree = context.scene.flow_net.tree
        node = tree.nodes.active if tree else None
        found = getattr(node, "part", None)
    return found or context.object


class FLOW_OT_run(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.run"
    bl_label = "Calculate"
    bl_description = "Work out the whole network over time and keep the result in the file. " \
                     "Turns Live off"

    def execute(self, context):
        return finish(self, context)


class FLOW_OT_restart(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.restart"
    bl_label = "Restart"
    bl_description = "Start the simulation again from zero: levels, charges and programs"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        live.restart(context.scene)
        return {'FINISHED'}


class FLOW_OT_proof(bpy.types.Operator):
    bl_idname = "flow_sim.proof"
    bl_label = "Check the Numbers"
    bl_description = "Compare over 200 results with handbooks and other programs. It runs in a hidden Blender for about a minute, and your scene is not touched"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        proof.begin()
        return {'FINISHED'}


class FLOW_OT_proof_open(bpy.types.Operator):
    bl_idname = "flow_sim.proof_open"
    bl_label = "Open Report"
    bl_description = "Show every number, what was expected and where to look it up, in your web browser"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        bpy.ops.wm.url_open(url=pathlib.Path(proof.now['path']).as_uri())
        return {'FINISHED'}


class FLOW_OT_clear(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.clear"
    bl_label = "Clear Result"
    bl_description = "Remove the result and give the parts their own materials back"

    def execute(self, context):
        clear(context)
        return {'FINISHED'}


class FLOW_OT_set_role(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.set_role"
    bl_label = "Set Type of Selected"
    bl_description = "Give every selected mesh the same type and settings as the active one"

    def execute(self, context):
        source = context.object
        if source is None or source.type != 'MESH':
            self.report({'ERROR'}, "Make a mesh the active object first")
            return {'CANCELLED'}
        for obj in context.selected_objects:
            if obj != source and obj.type == 'MESH':
                obj.flow_part.role = source.flow_part.role
                obj.flow_part.behavior = source.flow_part.behavior
                for key in FIELDS.get(source.flow_part.role, ()):
                    setattr(obj.flow_part, key, getattr(source.flow_part, key))
                pack = packs.pack_of(source)
                if pack and hasattr(pack, 'copy'):
                    pack.copy(source, obj)
        return {'FINISHED'}


class FLOW_OT_link(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.link"
    bl_label = "Link Selected to Active"
    bl_description = "Connect the selected parts to the active one, even across a gap"

    def execute(self, context):
        active = context.object
        others = [o for o in context.selected_objects if o != active and o.type == 'MESH']
        if active is None or active.type != 'MESH' or not others:
            self.report({'ERROR'}, "Select the parts, then Shift-click the one to link them to")
            return {'CANCELLED'}
        have = {item.target for item in active.flow_part.links}
        for obj in others:
            if obj not in have:
                active.flow_part.links.add().target = obj
        for obj in others:
            nodes.uncut(active, obj)
        nodes.schedule()
        return {'FINISHED'}


LISTS = {'LINK': ("part", "links"), 'CONTENT': ("part", "contents"),
         'SOURCE': ("part", "sources"),
         'REACTION': ("net", "reactions")}


class FLOW_OT_list(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.edit_list"
    bl_label = "Edit List"
    bl_description = "Add or remove a row"
    kind: EnumProperty(items=[(k, k.title(), "") for k in LISTS])
    index: IntProperty(default=-1, description="Row to remove, or -1 to add one")

    def execute(self, context):
        owner, name = LISTS[self.kind]
        if owner == "part" and part_object(context) is None:
            return {'CANCELLED'}
        rows = getattr(context.scene.flow_net if owner == "net" else part_object(context).flow_part, name)
        if self.index < 0:
            rows.add()
        elif self.index < len(rows):
            rows.remove(self.index)
        nodes.schedule()
        return {'FINISHED'}


class FLOW_OT_starters(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.starters"
    bl_label = "Add Starter Reactions"
    bl_description = "Add a few common reactions to begin with"

    def execute(self, context):
        add_starters(context.scene.flow_net)
        return {'FINISHED'}


class FLOW_MT_behavior(bpy.types.Menu):
    bl_idname = "FLOW_MT_behavior"
    bl_label = "Tank Extension"

    def draw(self, _context):
        col = self.layout.column()
        col.operator("flow_sim.set_behavior", text="Plain Tank").behavior = ""
        for key, (_pack, label, _text) in packs.behaviors().items():
            col.operator("flow_sim.set_behavior", text=label).behavior = key


class FLOW_OT_set_behavior(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.set_behavior"
    bl_label = "Set Tank Extension"
    bl_description = "Let an extension pack act on the fluid in this tank"
    behavior: StringProperty()

    @classmethod
    def description(cls, _context, props):
        found = packs.behaviors().get(props.behavior)
        return found[2] if found else "Only holds fluid"

    def execute(self, context):
        if part_object(context) is None or part_object(context).flow_part.role != 'TANK':
            self.report({'ERROR'}, "Select a tank first")
            return {'CANCELLED'}
        assign_behavior(part_object(context), self.behavior)
        return {'FINISHED'}


def assign_behavior(obj, key):
    obj.flow_part.behavior = key
    pack = packs.pack_of(obj)
    if pack:
        pack.assigned(obj, key.partition('.')[2])


class ConfigFile(ObjectMode):
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return super().poll(context) and part_object(context) is not None \
            and part_object(context).flow_part.role == 'TANK'

    def invoke(self, context, _event):
        self.filepath = self.filepath or f"{part_object(context).name}.json"
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class FLOW_OT_load_config(ConfigFile, bpy.types.Operator):
    bl_idname = "flow_sim.load_config"
    bl_label = "Load"
    bl_description = "Add the sources and reactions of a configuration file to this tank"

    def execute(self, context):
        try:
            sources, reactions = packs.load_configuration(bpy.path.abspath(self.filepath))
            for row in reactions:
                chemistry.parse(row['equation'])
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        net = context.scene.flow_net
        have = {r.equation for r in net.reactions}
        for rows, target in ((sources, part_object(context).flow_part.sources),
                             ([r for r in reactions if r['equation'] not in have],
                              net.reactions)):
            for row in rows:
                item = target.add()
                for key, val in row.items():
                    setattr(item, key, val)
        self.report({'INFO'}, f"Added {len(sources)} sources")
        return {'FINISHED'}


class FLOW_OT_save_config(ConfigFile, bpy.types.Operator):
    bl_idname = "flow_sim.save_config"
    bl_label = "Save"
    bl_description = "Save this tank's sources and the scene's reactions, to use elsewhere"

    def execute(self, context):
        path = bpy.path.ensure_ext(bpy.path.abspath(self.filepath), ".json")
        try:
            packs.save_configuration(path, part_object(context).name, part_object(context).flow_part.sources,
                                     context.scene.flow_net.reactions)
        except OSError as err:
            self.report({'ERROR'}, f"Could not save: {err}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Saved {path}")
        return {'FINISHED'}


class FLOW_OT_example(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.example"
    bl_label = "Add Example"
    bl_description = "Build a ready-made network at the 3D cursor and run it"
    kind: StringProperty()

    def execute(self, context):
        found = examples.BUILD.get(self.kind)
        extra = packs.examples().get(self.kind)
        if not found and not extra:
            self.report({'ERROR'}, f"There is no example called {self.kind}")
            return {'CANCELLED'}
        if self.kind == 'CHEMICALS':
            add_starters(context.scene.flow_net)
        context.scene.flow_net.scope.traces.clear()
        made = found(context) if found else extra[1](context, examples)
        if context.scene.flow_net.scope.traces and not bpy.app.background:
            bpy.app.timers.register(scope.show_beside, first_interval=0.02)
        for obj in context.selected_objects:
            obj.select_set(False)
        context.view_layer.objects.active = made[0]
        made[0].select_set(True)
        context.view_layer.update()
        nodes.ensure(context.scene)
        if context.scene.flow_net.live and not bpy.app.background:      # it starts by itself
            live.drop()
            if context.screen:
                live.show_colors(context.screen)
            self.report({'INFO'}, "Press Space to play")
            done = {'FINISHED'}
        else:
            done = finish(self, context)
        nodes.show_all(context, made, wait=0.4 if context.scene.flow_net.scope.traces else 0.1)
        return done


def use_style(now, name):
    """Give a look one of the ready-made, pack or saved styles."""
    found = styles.every(domain_of(now)).get(name)
    if found is None:
        raise ValueError(f"There is no style called {name}")
    look.assign(now, found)
    now.style = name


class StyleOperator:
    """Works on the look of the fluid, or on that of the electricity."""
    domain: EnumProperty(name="Style Of", default='FLUID', options={'HIDDEN', 'SKIP_SAVE'}, items=(
        ('FLUID', "Fluid", ""), ('ELECTRIC', "Electricity", "")))

    def look(self, context):
        net = context.scene.flow_net
        return net.power_look if self.domain == 'ELECTRIC' else net.look


class FLOW_OT_style(StyleOperator, bpy.types.Operator):
    bl_idname = "flow_sim.style"
    bl_label = "Use Style"
    bl_description = "Change how the fluid or the electricity looks. Nothing is calculated again"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty()

    def execute(self, context):
        try:
            use_style(self.look(context), self.name)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_save_style(StyleOperator, bpy.types.Operator):
    bl_idname = "flow_sim.save_style"
    bl_label = "Save Style"
    bl_description = "Keep the current look under a name, for all your files"
    name: StringProperty(name="Name", default="My Style")

    def invoke(self, context, _event):
        now = self.look(context).style
        self.name = now if now in styles.saved(self.domain) else f"My {now}"
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        name = self.name.strip()
        try:
            now = self.look(context)
            styles.save(name, {**look.values(now),
                               'picture': styles.picture(now.style, self.domain)}, self.domain)
        except (ValueError, OSError) as err:
            self.report({'ERROR'}, f"Could not save: {err}")
            return {'CANCELLED'}
        now.style = name
        self.report({'INFO'}, f"Saved {name}")
        return {'FINISHED'}


class FLOW_OT_remove_style(StyleOperator, bpy.types.Operator):
    bl_idname = "flow_sim.remove_style"
    bl_label = "Delete Saved Style"
    bl_description = "Delete this style from your saved styles. The current look stays"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        now = self.look(context)
        if now.style not in styles.saved(self.domain):
            self.report({'ERROR'}, "Only styles that you saved can be deleted")
            return {'CANCELLED'}
        like = styles.picture(now.style, self.domain)
        try:
            styles.remove(now.style, self.domain)
        except OSError as err:
            self.report({'ERROR'}, f"Could not save: {err}")
            return {'CANCELLED'}
        now.style = like
        return {'FINISHED'}


class FLOW_OT_next_style(StyleOperator, bpy.types.Operator):
    bl_idname = "flow_sim.next_style"
    bl_label = "Next Style"
    bl_description = "Go through the styles one by one"
    bl_options = {'REGISTER', 'UNDO'}
    step: IntProperty(default=1, options={'HIDDEN'})

    def execute(self, context):
        now, names = self.look(context), list(styles.every(self.domain))
        at = names.index(now.style) if now.style in names else 0
        use_style(now, names[(at + self.step) % len(names)])
        return {'FINISHED'}


class FLOW_OT_surprise(StyleOperator, bpy.types.Operator):
    bl_idname = "flow_sim.surprise"
    bl_label = "Surprise Me"
    bl_description = "Make up a new look. Click again for another, and save the ones you like"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        now = self.look(context)
        name, settings = look.surprise(random.Random(), self.domain)
        look.assign(now, settings)
        now.style = name
        return {'FINISHED'}


class FLOW_OT_reset_style(StyleOperator, bpy.types.Operator):
    bl_idname = "flow_sim.reset_style"
    bl_label = "Undo Changes to Style"
    bl_description = "Put every setting of this style back"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        use_style(self.look(context), self.look(context).style)
        return {'FINISHED'}


class FLOW_OT_add_model(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.add_model"
    bl_label = "Add Sim Part"
    bl_description = "Add this part with its simple model at the 3D cursor"
    model: StringProperty(options={'HIDDEN'})
    size: FloatProperty(name="Size", default=0.4, min=0.001, soft_max=10.0, subtype='DISTANCE')

    def invoke(self, context, _event):
        role = models.MODELS[self.model][1] if self.model in models.MODELS else self.model
        self.size = grow.SIZES.get(role, 1.0 if role in model.TUBES else grow.SIZE)
        return self.execute(context)

    def execute(self, context):
        if self.model in model.TUBES:
            role, domain = self.model, 'ELECTRIC' if self.model == 'CABLE' else 'FLUID'
            obj = examples.tube(context, NAMES[role], role, [(0, 0, 0), (self.size, 0, 0)],
                                grow.ACROSS[domain] * self.size)
        elif self.model in models.MODELS:
            _build, role, shape, _tilts = models.MODELS[self.model]
            size = [self.size * k for k in shape]
            obj = examples.add(context, models.NAMES.get(self.model, NAMES[role]),
                               models.build(self.model, NAMES[role], size), role, {})
            obj.location = context.scene.cursor.location + Vector((0, 0, size[2] / 2))
        else:
            return {'CANCELLED'}
        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class FLOW_OT_use_model(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.use_model"
    bl_label = "Use Simple Model"
    bl_description = "Replace the mesh of this part with a simple model of the same size"
    model: StringProperty(options={'HIDDEN'})

    def execute(self, context):
        obj = part_object(context)
        if obj is None or models.MODELS.get(self.model, (0, ''))[1] != obj.flow_part.role:
            return {'CANCELLED'}
        spots = [Vector(c) for c in obj.bound_box]
        low, high = (Vector(f(p[k] for p in spots) for k in range(3)) for f in (min, max))
        if min(high - low) <= 0:
            self.report({'ERROR'}, f"{obj.name} is flat, so its size cannot be used")
            return {'CANCELLED'}
        before = model.touching(context.scene)
        build.show_shell(obj, False)
        mesh = models.build(self.model, obj.data.name, high - low)
        mesh.transform(Matrix.Translation((low + high) / 2))
        mesh['flow_port'] = list(Vector(mesh['flow_port']) + (low + high) / 2)
        obj.data = mesh
        net = context.scene.flow_net
        if net.see_through and any(getattr(net, name) for name in RESULTS):
            build.show_shell(obj, True)
        context.view_layer.update()
        # A model fills its box less, so parts that no longer touch it get a link instead.
        now = {frozenset(pair[:2]) for pair in model.touching(context.scene)}
        for a, b, end, other in before:
            if obj in (a, b) and frozenset((a, b)) not in now \
                    and model.connect_mode(a, net) != 'LINKS' != model.connect_mode(b, net) \
                    and nodes.find_link(a, b)[0] is None:
                item = a.flow_part.links.add()
                item.target, item.end, item.target_end = b, end, other
                for part in (a, b):
                    if model.connect_mode(part, net) == 'TOUCH':
                        part.flow_part.connect = 'BOTH'
        nodes.refresh(context.scene, True)
        return {'FINISHED'}


class FLOW_MT_models(bpy.types.Menu):
    bl_idname = "FLOW_MT_models"
    bl_label = "Simple Model"

    def draw(self, context):
        obj = part_object(context)
        for key in models.fitting(obj.flow_part.role) if obj else ():
            op = self.layout.operator("flow_sim.use_model", icon='MESH_DATA',
                                      text=models.NAMES.get(key, NAMES[obj.flow_part.role]))
            op.model = key


class FLOW_MT_add_model(bpy.types.Menu):
    bl_idname = "FLOW_MT_add_model"
    bl_label = "Sim Part"

    def draw(self, _context):
        for name, roles in GROUPS:
            self.layout.label(text=name)
            for role in roles:
                for key in models.fitting(role) or (role,):
                    self.layout.operator("flow_sim.add_model", icon=grow.ICONS[role],
                                         text=models.NAMES.get(key, NAMES[role])).model = key
            self.layout.separator()


def draw_view_add_menu(self, context):
    if context.mode == 'OBJECT':
        self.layout.separator()
        self.layout.menu("FLOW_MT_add_model", icon='MOD_FLUIDSIM')


class FLOW_OT_measure(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.measure"
    bl_label = "Measure Size"
    bl_description = "Work out what the selected parts can hold or carry"

    def execute(self, context):
        unit = context.scene.unit_settings.scale_length or 1.0
        depsgraph = context.evaluated_depsgraph_get()
        found = [o for o in {part_object(context), *context.selected_objects}
                 if o and o.type == 'MESH' and o.flow_part.role in MEASURED]
        if not found:
            self.report({'ERROR'}, "Select a part whose size matters, such as a tank or a battery")
            return {'CANCELLED'}
        try:
            for obj in found:
                measure(obj, geometry.shape_of(obj, depsgraph), unit)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        self.report({'INFO'}, "; ".join(f"{o.name}: {o.flow_part.measured}" for o in found))
        return {'FINISHED'}


class FLOW_OT_export(bpy.types.Operator):
    bl_idname = "flow_sim.export"
    bl_label = "Save Numbers as CSV"
    bl_description = "Save every part's values at every frame, one file per network"
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.csv", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        net = context.scene.flow_net
        return bool(net.electric_field or net.fluid_field)

    def invoke(self, context, _event):
        self.filepath = self.filepath or "simblend.csv"
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        net = context.scene.flow_net
        base = bpy.path.abspath(self.filepath)
        base = base[:-4] if base.lower().endswith(".csv") else base
        saved = []
        for key in ("electric", "fluid"):
            obj = getattr(net, f"{key}_field")
            if obj:
                path = f"{base}_{key}.csv"
                try:
                    with open(path, "w", newline="", encoding="utf-8") as file:
                        csv.writer(file).writerows(display.export_rows(obj))
                except OSError as err:
                    self.report({'ERROR'}, f"Could not save: {err}")
                    return {'CANCELLED'}
                saved.append(path)
        self.report({'INFO'}, "Saved " + " and ".join(saved))
        return {'FINISHED'}


class FLOW_OT_save_plan(bpy.types.Operator):
    bl_idname = "flow_sim.save_plan"
    bl_label = "Save as JSON"
    bl_description = "Write the whole network and breadboard as a text file that scripts, AI helpers and Load JSON can read"
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(model.parts_in(context.scene))

    def invoke(self, context, _event):
        self.filepath = self.filepath or "simblend.json"
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        path = bpy.path.ensure_ext(bpy.path.abspath(self.filepath), ".json")
        try:
            with open(path, "w", encoding="utf-8") as file:
                json.dump(api.read(context.scene), file, indent=1)
        except OSError as err:
            self.report({'ERROR'}, f"Could not save: {err}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Saved {path}")
        return {'FINISHED'}


class FLOW_OT_load_plan(bpy.types.Operator):
    bl_idname = "flow_sim.load_plan"
    bl_label = "Load JSON"
    bl_description = "Build what a file describes. If something in it is wrong, nothing changes"
    bl_options = {'REGISTER', 'UNDO'}
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})
    clear: BoolProperty(name="Replace What Is There", description="Remove the parts of this scene first")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        try:
            with open(bpy.path.abspath(self.filepath), encoding="utf-8") as file:
                made = api.build(json.load(file), context.scene, self.clear, undo=False)
        except (OSError, ValueError) as err:
            for text in getattr(err, 'problems', [str(err)])[:8]:
                self.report({'ERROR'}, text)
            return {'CANCELLED'}
        self.report({'INFO'}, f"Built {len(made)} parts")
        return {'FINISHED'}


def readout(context, obj):
    """Lines of values for one part, from every network it belongs to."""
    net = context.scene.flow_net
    out = []
    for field in (net.electric_field, net.fluid_field):
        if field:
            out += display.lines_for(field, obj.name, context.scene.frame_current)
    return out


def _speed(layout):
    """What SimBlend has cost Blender in the last seconds, the largest first."""
    rows = sorted(pace.lately().items(), key=lambda row: -row[1][0] * row[1][1])[:6]
    grid = layout.column(align=True)
    for name, (often, mean, longest) in rows:
        row = grid.split(factor=0.5)
        row.label(text=name)
        row.label(text=f"{mean:.1f} ms, longest {longest:.0f}")
    if rows:
        layout.label(text=f"Uses {sum(often * mean for _, (often, mean, _) in rows) / 10:.0f}% of Blender's time")
    else:
        layout.label(text="Nothing has run in the last seconds")


class FlowPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Sim"


class FLOW_PT_network(FlowPanel, bpy.types.Panel):
    bl_label = "Network"

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        if context.space_data.type == 'VIEW_3D':
            updater.draw_notice(layout)
        if context.space_data.type == 'VIEW_3D' and context.workspace.name != workspace.NAME:
            layout.operator("flow_sim.workspace", icon='NODETREE')
        prefs = context.preferences.addons.get(__package__)
        if prefs and context.space_data.type == 'NODE_EDITOR':
            layout.prop(prefs.preferences, "auto_mesh")
        layout.use_property_split = True
        layout.prop(net, "connect")
        layout.prop(net, "follow")
        layout.prop(net, "mend")
        col = layout.column(align=True)
        col.prop(net, "frame_start")
        col.prop(net, "length", text="Calculate")
        size = live.baked_size(context.scene)
        if size > 50e6:
            sub = col.column()
            sub.alert = size > 500e6
            sub.label(text=f"Adds about {size / 1e6:,.0f} MB to the file", icon='ERROR' if sub.alert else 'INFO')
        col.prop(net, "time_scale", text="Time Scale")
        layout.prop(net, "run_length")
        if net.run_length == 'FIT':
            layout.prop(net, "fit_most")
        if net.run_length != 'ENDLESS':
            layout.prop(net, "record_inputs")
        layout.prop(net, "liquid")
        if net.liquid == 'CUSTOM':
            layout.prop(net, "density", text="kg/m3")
            layout.prop(net, "viscosity", text="Pa s")
        head, body = layout.panel("flow_accuracy", default_closed=True)
        head.label(text="Accuracy and Detail")
        if body:
            body.row().prop(net, "live_accuracy", text="Live", expand=True)
            body.row().prop(net, "detail", expand=True)
            body.prop(net, "particles", text="Moving Pieces")
            body.prop(net, "memory")
            col = body.column(align=True)
            col.label(text="For Calculate")
            col.prop(net, "substeps", text="Steps")
            col.prop(net, "chem_steps", text="Chemistry")
        head, body = layout.panel("flow_speed", default_closed=True)
        head.label(text="Speed")
        if body:
            _speed(body)
        head, body = layout.panel("flow_proof", default_closed=True)
        head.label(text="Accuracy Check")
        if body:
            proof.draw(body)
        row = layout.row(align=True)
        row.scale_y = 1.4
        row.prop(net, "live", icon='PLAY', toggle=True)
        if net.live:
            row.operator("flow_sim.restart", text="", icon='FILE_REFRESH')
        row.operator("flow_sim.run", icon='FILE_TICK')
        if net.summary:
            col = layout.column(align=True)
            for line in net.summary.replace(" connections, ", " connections\n").split("\n"):
                col.label(text=line)
            if net.live:
                col.label(text=live.progress(context.scene))
            row = layout.row(align=True)
            row.operator("flow_sim.export", icon='EXPORT')
            if not net.live:
                row.operator("flow_sim.clear", text="", icon='TRASH')
        elif net.live and net.warnings:
            layout.label(text=net.warnings, icon='INFO')
        row = layout.row(align=True)
        row.operator("flow_sim.save_plan", icon='FILE_TICK')
        row.operator("flow_sim.load_plan", icon='FILE_FOLDER')


class FLOW_PT_check(FlowPanel, bpy.types.Panel):
    bl_label = "Circuit Check"

    def draw_header_preset(self, context):
        rows = check.rows(context.scene.flow_net)
        if rows:
            row = self.layout.row()
            row.alert = rows[0][0]
            row.label(text=str(len(rows)), icon='CANCEL' if rows[0][0] else 'ERROR')

    def draw(self, context):
        draw_findings(self.layout, context.scene.flow_net,
                      context.region.width / max(context.preferences.system.ui_scale, 0.1) - 40)


def draw_light(layout, context, obj):
    """What light a panel gets from the scene."""
    scene, box = context.scene, layout.box()
    found = sun.light(scene, obj, scene.frame_current)
    box.label(text=f"Now {found.share * 100:.{0 if found.share > 0.1 else 1}f}% of full sun", icon='LIGHT_SUN')
    for name, share in found.sources[:4]:
        box.label(text=f"{name}: {share * 100:.1f}%", icon='BLANK1')
    box.prop(scene.flow_net, "full_sun")
    odd = sun.needs_reading(scene)
    if odd:
        box.label(text=f"{odd[0]} moves by a constraint, driver or physics", icon='INFO')
        box.operator("flow_sim.read_light", icon='FILE_REFRESH', text="Read the Light Again" if 'flow_sunlight' in obj else "Read the Light")


class FLOW_PT_part(FlowPanel, bpy.types.Panel):
    bl_label = "Selected Part"

    def draw(self, context):
        layout, obj = self.layout, part_object(context)
        layout.use_property_split = True
        if obj is None or obj.type != 'MESH':
            layout.label(text="Select a mesh to make it a part", icon='INFO')
            return
        part = obj.flow_part
        layout.label(text=obj.name, icon='MESH_DATA')
        if bench.is_bench(obj):
            bench_view.draw_settings(layout, context, obj)
            for line in readout(context, obj):
                layout.label(text=line)
            return
        layout.prop(part, "role")
        if len(context.selected_objects) > 1:
            layout.operator("flow_sim.set_role", text="Copy to Other Selected")
        if part.role == 'NONE':
            return
        if models.fitting(part.role):
            layout.menu("FLOW_MT_models", icon='MESH_DATA')
        col = layout.column(align=True)
        for key in fields(part, FIELDS):
            row = col.row(align=True)
            row.active = key != "sunlight" or not part.use_world
            row.prop(part, key, text=LABELS.get((part.role, key)))
        if part.role == 'SOLAR' and part.use_world:
            draw_light(layout, context, obj)
        if part.role == 'CABLE' and part.metal == 'CUSTOM':
            col.prop(part, "resistivity")
        if part.role == 'BATTERY' and part.technology == 'CUSTOM':
            for key in ("own_density", "own_charge", "own_discharge", "own_efficiency", "own_again", "own_full"):
                col.prop(part, key)
        if part.role in model.ELECTRIC and part.role != 'CAPACITOR':
            layout.operator("flow_sim.step_down", icon='SORT_ASC')
        if part.role in MEASURED:
            row = layout.row()
            row.label(text=part.measured or "Size not measured yet")
            row.operator("flow_sim.measure", text="", icon='FILE_REFRESH')
        if part.role == 'PUMP' and part.powered:
            col.prop(part, "volts", text="Motor Voltage (V)")
            col.prop(part, "watts_set")
            if part.watts_set:
                col.prop(part, "watts", text="Motor Watts")
        if part.role == 'TANK' and (packs.behaviors() or part.behavior):
            found = packs.behaviors().get(part.behavior)
            layout.menu("FLOW_MT_behavior",
                        text=found[1] if found else part.behavior or "Plain Tank")
        if part.role in {'TANK', 'SUPPLY'}:
            for pack in packs.packs().values():
                pack.draw(layout, context, obj)
            box = layout.box()
            row = box.row()
            row.label(text="Added chemicals")
            op = row.operator("flow_sim.edit_list", text="", icon='ADD')
            op.kind, op.index = 'CONTENT', -1
            for k, item in enumerate(part.contents):
                row = box.row(align=True)
                row.use_property_split = False
                row.prop(item, "name", text="")
                row.prop(item, "grams")
                op = row.operator("flow_sim.edit_list", text="", icon='X')
                op.kind, op.index = 'CONTENT', k
            grams = {matter.find(i.name.strip()) or i.name.strip(): i.grams for i in part.contents if i.grams > 0 and i.name.strip()}
            if len(grams) > 1 and context.scene.flow_net.chem_library:
                for line in chem_view.glance(grams) or ("Working out what they do",):
                    box.label(text=line, icon='BLANK1')
            box.operator("flow_sim.chemistry", icon='MOD_FLUIDSIM')
        if part.role == 'TANK':
            box = layout.box()
            row = box.row()
            row.label(text="Sources and uses, per hour")
            op = row.operator("flow_sim.edit_list", text="", icon='ADD')
            op.kind, op.index = 'SOURCE', -1
            for k, item in enumerate(part.sources):
                row = box.row(align=True)
                row.use_property_split = False
                row.prop(item, "chemical", text="")
                row.prop(item, "amount", text="")
                row.prop(item, "kind", text="")
                op = row.operator("flow_sim.edit_list", text="", icon='X')
                op.kind, op.index = 'SOURCE', k
            row = box.row(align=True)
            row.operator("flow_sim.load_config", icon='IMPORT')
            row.operator("flow_sim.save_config", icon='EXPORT')
        lines = readout(context, obj)
        if lines:
            box = layout.box()
            box.label(text=f"At frame {context.scene.frame_current}")
            for line in lines:
                box.label(text=line)


class FLOW_PT_links(FlowPanel, bpy.types.Panel):
    bl_label = "Connections"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout, net, obj = self.layout, context.scene.flow_net, part_object(context)
        layout.use_property_split = True
        if obj and obj.type == 'MESH' and obj.flow_part.role != 'NONE':
            layout.prop(obj.flow_part, "connect", text="This Part")
            mode = model.connect_mode(obj, net)
            if mode == 'TOUCH' and obj.flow_part.links:
                layout.label(text="Links are ignored in this mode", icon='INFO')
            for k, item in enumerate(obj.flow_part.links):
                row = layout.row(align=True)
                row.use_property_split = False
                row.prop(item, "target", text="")
                op = row.operator("flow_sim.edit_list", text="", icon='X')
                op.kind, op.index = 'LINK', k
            op = layout.operator("flow_sim.edit_list", text="Add Link", icon='ADD')
            op.kind, op.index = 'LINK', -1
        layout.operator("flow_sim.link", icon='LINKED')
        layout.prop(net, "touch_distance")
        layout.prop(net, "contact_ohms")


class FLOW_PT_chemistry(FlowPanel, bpy.types.Panel):
    bl_label = "Chemistry"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        for k, item in enumerate(net.reactions):
            box = layout.box()
            row = box.row(align=True)
            row.prop(item, "use", text="")
            row.prop(item, "equation", text="")
            op = row.operator("flow_sim.edit_list", text="", icon='X')
            op.kind, op.index = 'REACTION', k
            row = box.row()
            row.prop(item, "instant")
            if not item.instant:
                row.prop(item, "rate")
        op = layout.operator("flow_sim.edit_list", text="Add Reaction", icon='ADD')
        op.kind, op.index = 'REACTION', -1
        layout.operator("flow_sim.starters")


class LookPanel(FlowPanel):
    bl_category = "Look"


def _choices(layout, owner, key, columns=2, but=(), names=None):
    """All options of a setting as buttons, with the current one pressed."""
    grid = layout.grid_flow(row_major=True, columns=columns, even_columns=True, align=True)
    for item in owner.bl_rna.properties[key].enum_items:
        if item.identifier not in but:
            grid.prop_enum(owner, key, item.identifier,
                           text=(names or {}).get(item.identifier, item.name))


def _sliders(layout, owner, *keys):
    col = layout.column(align=True)
    for key in keys:
        col.prop(owner, key, slider=True)


class FLOW_PT_structure(FlowPanel, bpy.types.Panel):
    bl_label = "Structure"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        loads.draw_settings(self.layout, context)


class FLOW_PT_look(LookPanel, bpy.types.Panel):
    bl_label = "Style"

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        layout.row().prop(net, "look_page", expand=True)
        domain, power = net.look_page, net.look_page == 'ELECTRIC'
        now = net.power_look if power else net.look
        result = net.electric_carriers if power else net.fluid_carriers
        old = result and result.get('flow_kind') == 'CARRIERS'
        if not result or old:
            box = layout.box()
            what = "the electricity" if power else "the fluid"
            box.label(text="Calculate again to use the styles" if old else
                      f"Connect some parts to see {what}" if net.live else
                      f"Turn on Live or press Calculate to see {what}", icon='INFO')
        row = layout.row(align=True)
        for step, icon in ((-1, 'TRIA_LEFT'), (0, None), (1, 'TRIA_RIGHT')):
            if step:
                side = row.column(align=True)
                side.scale_y = 5.5
                op = side.operator("flow_sim.next_style", text="", icon=icon)
                op.step, op.domain = step, domain
            else:
                row.template_icon_view(now, "gallery", show_labels=True, scale=5.5,
                                       scale_popup=6.0)
        known = styles.every(domain).get(now.style)
        changed = known is None or look.differs(now, known)
        row = layout.row(align=True)
        row.label(text=now.style + (" (changed)" if known and changed else ""))
        if known and changed:
            row.operator("flow_sim.reset_style", text="", icon='LOOP_BACK').domain = domain
        row.operator("flow_sim.save_style", text="", icon='ADD').domain = domain
        if now.style in styles.saved(domain):
            row.operator("flow_sim.remove_style", text="", icon='TRASH').domain = domain
        layout.operator("flow_sim.surprise", icon='SHADERFX').domain = domain

        col = layout.column(align=True)
        col.label(text="Inside batteries and cables" if power else "Inside tanks and pipes")
        _choices(col, now, "contents", names={'LIQUID': "Solid Glow"} if power else None)
        col = layout.column(align=True)
        col.label(text="Moving along")
        _choices(col, now, "movers", but=() if power else ('LIGHTNING', 'WAVES'),
                 names={'BUBBLES': "Sparks"} if power else None)
        strands = now.movers in {'LIGHTNING', 'WAVES'}
        _sliders(layout, now, "speed", *(("amount", "size") if now.movers != 'NONE' else ()),
                 *(("reach",) if strands else ()), *(("aura", "heat", "photons") if power else ()))

        solid, dots = now.contents == 'LIQUID', now.contents == 'DOTS'
        for key, title, use, names in (
                ("surface", "Surface", solid and not power, ("waves", "foam", "bubbles")),
                ("pulses", "Pulses in Cables" if power else "Pulses in Pipes", solid,
                 ("pulse", "pulse_spacing", "swell")),
                ("drops", "Dots", dots, ("dot_size", "drift")),
                ("pieces", "Moving Pieces", now.movers != 'NONE' or not solid or now.bubbles > 0,
                 (("length",) if now.movers == 'STREAKS' else ())
                 + ("piece_opacity", "piece_glow", "softness")),
                ("material", "Material", True,
                 ("opacity", "glow", "gloss") if solid else ("gloss",))):
            if use:
                head, body = layout.panel(f"flow_look_{key}", default_closed=True)
                head.label(text=title)
                if body:
                    _sliders(body, now, *names)


def _own_color(layout, now):
    row = layout.row(align=True)
    row.prop(now, "tint", slider=True)
    if now.tint:
        row.prop(now, "tint_color", text="")


class FLOW_PT_color(LookPanel, bpy.types.Panel):
    bl_label = "Color"

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        if net.look_page == 'ELECTRIC':
            col = layout.column(align=True)
            col.label(text="Electricity shows")
            _choices(col, net, "electric_color", 2)
            if net.electric_color == 'SIGNAL':
                layout.label(text="Same colors as on the oscilloscope", icon='FORCE_HARMONIC')
            else:       # one color for all would hide the signals
                _own_color(layout, net.power_look)
            return
        col = layout.column(align=True)
        col.label(text="Fluid shows")
        _choices(col, net, "fluid_color")
        if net.fluid_color == 'CHEMICAL':
            layout.prop_search(net, "color_chemical", net, "chemicals", text="")
        if net.fluid_color in {'MIXTURE', 'CHEMICAL'}:
            if not net.chemicals:
                layout.label(text="Chemicals show up here after calculating", icon='INFO')
            elif len(net.chemicals) <= 40:
                grid = layout.column(align=True)
                for item in net.chemicals:
                    if net.fluid_color == 'MIXTURE' or item.name == net.color_chemical:
                        row = grid.split(factor=0.6)
                        row.label(text=item.name)
                        row.prop(item, "color", text="")
        _own_color(layout, net.look)


class FLOW_PT_tags(LookPanel, bpy.types.Panel):
    bl_label = "Labels"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header_preset(self, context):
        self.layout.prop(context.scene.flow_net, "show_labels", text="")

    def draw(self, context):
        self.layout.active = context.scene.flow_net.show_labels
        tags.draw_settings(self.layout, context.scene.flow_net.tags)


class FLOW_PT_charge(LookPanel, bpy.types.Panel):
    bl_label = "Charge of Batteries and Capacitors"

    def draw(self, context):
        row = self.layout.row(align=True)
        for key, text, icon in (("charge_bar", "Bar", 'SNAP_FACE'), ("charge_text", "In Label", 'LINENUMBERS_ON'),
                                ("charge_model", "Fill Model", 'MOD_FLUIDSIM')):
            row.prop(context.scene.flow_net, key, text=text, icon=icon, toggle=True)


class FLOW_PT_display(LookPanel, bpy.types.Panel):
    bl_label = "Show"

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        for key, text, icon in (("show_labels", "Labels", 'LINENUMBERS_ON'),
                                ("see_through", "See-Through", 'XRAY'),
                                ("show_field", "Contents", 'SNAP_VOLUME'),
                                ("show_particles", "Moving Pieces", 'PARTICLES'),
                                ("show_ground", "Ground", 'SORT_ASC')):
            grid.prop(net, key, text=text, icon=icon, toggle=True)


class FLOW_PT_examples(FlowPanel, bpy.types.Panel):
    bl_label = "Examples"

    def draw(self, _context):
        draw_examples(self.layout.column(align=True))


def _warn(shader, x, y, size, serious):
    """A yellow triangle, or a red octagon where something could break, with a mark in it."""
    import blf
    from gpu_extras.batch import batch_for_shader
    count, turn = (8, math.pi / 8) if serious else (3, math.pi / 2)
    for grow_, color in ((1.35, (0.03, 0.03, 0.03, 1)),
                         (1.05, (0.9, 0.1, 0.08, 1) if serious else (1.0, 0.78, 0.1, 1))):
        ring = [(x + size * grow_ * math.cos(turn + 2 * math.pi * k / count),
                 y + size * grow_ * math.sin(turn + 2 * math.pi * k / count)) for k in range(count)]
        shader.uniform_float("color", color)
        batch_for_shader(shader, 'TRIS', {"pos": [p for k in range(1, count - 1)
                                                  for p in (ring[0], ring[k], ring[k + 1])]}).draw(shader)
    blf.disable(0, blf.SHADOW)
    blf.size(0, size * 1.4)
    blf.color(0, *((1, 1, 1, 1) if serious else (0.1, 0.08, 0, 1)))
    wide = blf.dimensions(0, "!")[0]
    blf.position(0, x - wide / 2, y - size * 0.5, 0)
    blf.draw(0, "!")
    blf.enable(0, blf.SHADOW)
    blf.size(0, 12 * bpy.context.preferences.system.ui_scale)


def _gauge(shader, x, y, tall, now, ui):
    """A bar next to a capacitor that fills and empties with its volts, from their lowest to their highest."""
    from gpu_extras.batch import batch_for_shader
    volts, low, high, amps = now
    fill = (volts - low) / max(high - low, 1e-12)
    into = amps * (volts or 1) > 0
    wide, color = 9 * ui, (0.25, 0.85, 1.0, 1) if into else (1.0, 0.6, 0.15, 1)

    def shape(points, tone, kind='TRI_STRIP'):
        shader.uniform_float("color", tone)
        batch_for_shader(shader, kind, {"pos": points}).draw(shader)

    def bar(x0, y0, x1, y1, tone):
        shape([(x0, y0), (x1, y0), (x0, y1), (x1, y1)], tone)

    bar(x - 2 * ui, y - 2 * ui, x + wide + 2 * ui, y + tall + 2 * ui, (0.9, 0.95, 1, 0.9))
    bar(x, y, x + wide, y + tall, (0.05, 0.06, 0.08, 1))
    bar(x, y, x + wide, y + tall * (0.08 + 0.92 * fill), color)
    middle, tip = y + tall / 2, 7 * ui * (1 if into else -1)
    left = x - 14 * ui
    shape([(left - 6 * ui, middle - tip / 2), (left + 6 * ui, middle - tip / 2), (left, middle + tip)], color, 'TRIS')


def draw_banner(context, text):
    """One line at the bottom of the view, so nobody takes slow motion for the real speed."""
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader
    ui = context.preferences.system.ui_scale
    left = sum(r.width for r in context.area.regions if r.type == 'TOOLS' and r.width > 1)
    blf.size(0, 14 * ui)
    wide, x, y = blf.dimensions(0, text)[0], left + 24 * ui, 24 * ui
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    shader.uniform_float("color", (0.05, 0.06, 0.08, 0.8))
    batch_for_shader(shader, 'TRI_STRIP', {"pos": [(x - 10 * ui + a * (wide + 20 * ui), y - 9 * ui + b * 28 * ui)
                                                   for a, b in ((0, 0), (1, 0), (0, 1), (1, 1))]}).draw(shader)
    blf.color(0, 1.0, 0.85, 0.35, 1)
    blf.position(0, x, y, 0)
    blf.draw(0, text)
    gpu.state.blend_set('NONE')


@timed("Labels in 3D")
def draw_labels():
    """Write each part's values next to it in the 3D view."""
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    context = bpy.context
    net = context.scene.flow_net
    if not (net.electric_field or net.fluid_field) or not context.space_data.overlay.show_overlays:
        return
    if net.slow:
        draw_banner(context, slow.banner(context.scene))
    marks = tags.draw(readout, _gauge)
    if not marks:
        return
    blf.enable(0, blf.SHADOW)
    blf.shadow(0, 5, 0, 0, 0, 0.9)
    shader, ui = gpu.shader.from_builtin('UNIFORM_COLOR'), context.preferences.system.ui_scale
    gpu.state.blend_set('ALPHA')
    for level, spot in sorted(marks, key=lambda m: m[0]):       # on top of every text
        _warn(shader, spot.x - 12 * ui, spot.y + 12 * ui, 11 * ui, level == 2)
    gpu.state.blend_set('NONE')
    blf.disable(0, blf.SHADOW)


def fields(part, table):
    """The settings to show. A direct current source has no frequency or wave."""
    return [key for key in table[part.role]
            if (part.role != 'GENERATOR' or part.power_type == 'AC' or key not in {"hertz", "wave_shape"})
            and (part.role != 'SENSOR' or key in {"sensor_type", "axis", components.SENSORS[part.sensor_type].key,
                                                  SPANS.get(part.sensor_type)})]


SPANS = {'FLOW': "span_gpm", 'PRESSURE': "span_psi"}
NODE_FIELDS = {**FIELDS, 'BATTERY': ("technology", "volts", "fill"),
               'GENERATOR': ("running", "power_type", "volts", "hertz", "max_amps"),
               'LOAD': ("running", "volts", "watts"), 'RESISTOR': ("resistance",),
               'CAPACITOR': ("capacitor_type", "microfarads"), 'INDUCTOR': ("millihenries",),
               'DIODE': ("diode_type",), 'LED': ("led_color", "led_amps"),
               'FUSE': ("fuse_amps", "fuse_speed"), 'RELAY': ("relay_rest", "coil_volts"),
               'MOTOR': ("running", "motor_type", "volts", "watts"), 'SOLAR': ("use_world", "sunlight", "panel_watts", "panel_volts"),
               'CONVERTER': ("running", "out_volts"),
               'INVERTER': ("running", "ac_volts", "hertz", "wave_shape"),
               'RECTIFIER': ("rectifier_type", "smoothing"), 'PWM': ("running", "duty", "khz"),
               'SENSOR': ("sensor_type", "degrees", "lux", "inches", "motion", "moisture", "watch", "span_gpm", "span_psi"),
               'POTENTIOMETER': ("position", "resistance"), 'TRANSISTOR': ("transistor_type",),
               'BUZZER': ("volts",), 'CELL': ("anode", "cathode", "watch"), 'CABLE': ("metal", "diameter"),
               'TANK': ("fill", "celsius"), 'PIPE': ("pipe_wall", "diameter"),
               'PUMP': ("running", "psi", "max_gpm"), 'VALVE': ("opened",)}


def draw_node(node, context, layout):
    """The body of a node: its mesh, its main settings and its values right now."""
    row = layout.row(align=True)
    row.prop(node, "part", text="")
    row.operator("flow_sim.guide", text="", icon='HELP', emboss=False).role = node.role
    if node.part is None:
        col = layout.column(align=True)
        for source, text, icon in (('SELECTED', "Use Selected Mesh", 'RESTRICT_SELECT_OFF'),
                                   ('NEW', "Simple Model", 'ADD')):
            op = col.operator("flow_sim.node_mesh", text=text, icon=icon)
            op.node, op.source = node.name, source
        return
    part = node.part.flow_part
    col = layout.column(align=True)
    for key in fields(part, NODE_FIELDS):
        if key != "sunlight" or not part.use_world:
            col.prop(part, key, text=LABELS.get((node.role, key)))
    if node.role == 'TANK' and (packs.behaviors() or part.behavior):
        found = packs.behaviors().get(part.behavior)
        layout.context_pointer_set("flow_object", node.part)
        layout.menu("FLOW_MT_behavior", text=found[1] if found else part.behavior or "Plain Tank")
    lines = readout(context, node.part)
    if lines:
        col = layout.box().column(align=True)
        col.scale_y = 0.75
        for line in lines[:4]:
            col.label(text=line)
    told = nodes.power_notes(node)      # known before anything is calculated
    texts = {text for _serious, text in told}
    told += [(serious, text) for serious, name, text in check.rows(context.scene.flow_net)
             if name == node.part.name and text not in texts]
    for serious, text in told:
        paragraph(layout, text, node.width, serious)
        if (serious, node.part.name, text) in check.rows(context.scene.flow_net):
            fix.draw(layout, node.part.name, text)


def draw_bench_node(node, context, layout):
    """The body of a node for something on the breadboard."""
    obj = node.thing
    if obj is None:
        layout.label(text="It is no longer there")
        return
    row = layout.row(align=True)
    row.label(text=boards.BOARDS[obj.flow_bench.board].label if obj.flow_bench.kind == 'CONTROLLER' else bench.KINDS[obj.flow_bench.kind].label,
              icon='MESH_GRID')
    row.operator("flow_sim.guide", text="", icon='HELP', emboss=False).role = guide_text.page_of(obj.flow_bench.kind, obj.flow_bench.board)
    if obj.flow_bench.kind != 'CONTROLLER':
        col = layout.column(align=True)
        for key in fields(obj.flow_part, NODE_FIELDS):
            if key not in {"sensor_type", "transistor_type", "relay_rest", "technology", "power_type", "motor_type", "capacitor_type"}:
                col.prop(obj.flow_part, key, text=LABELS.get((obj.flow_part.role, key)))
    lines = readout(context, obj)
    if lines:
        col = layout.box().column(align=True)
        col.scale_y = 0.75
        for line in lines[:4]:
            col.label(text=line)
    for serious, name, text in check.rows(context.scene.flow_net):
        if name == obj.name:
            paragraph(layout, text, node.width, serious)
            fix.draw(layout, name, text)


def paragraph(layout, text, wide, serious, name=""):
    """A finding over as many lines as it needs. With a name, a click selects that part."""
    box = layout.box().column(align=True)
    box.alert = serious and bool(name)      # on a node its color tells it
    icon, rows = 'CANCEL' if serious else 'ERROR', textwrap.wrap(text, max(int(wide / 6.6) - 4, 12))
    if name:
        box.operator("flow_sim.select_part", text=name, icon=icon, emboss=False).name = name
    col = box.column(align=True)
    col.scale_y = 0.75
    for k, row in enumerate(rows):
        col.label(text=row, icon='BLANK1' if k or name else icon)


def draw_findings(layout, net, wide):
    """Everything that the circuit check found, the emergencies first."""
    rows = check.rows(net)
    if not net.summary:
        layout.label(text=net.warnings or "Nothing to check yet", icon='INFO')
        return
    if not rows:
        layout.label(text="No weak points found", icon='CHECKMARK')
    for title, level in (("Could break something", True), ("Worth a look", False)):
        found = [row[1:] for row in rows if row[0] == level]
        if found:
            head = layout.row()
            head.alert = level
            head.label(text=f"{title} ({len(found)})", icon='CANCEL' if level else 'ERROR')
        for name, text in found:
            paragraph(layout, text[:1].upper() + text[1:], wide, level, name)
            if name:
                fix.draw(layout, name, text)
    layout.prop(net, "suggest")


class FLOW_OT_select_part(bpy.types.Operator):
    bl_idname = "flow_sim.select_part"
    bl_label = "Select Part"
    bl_description = "Select this part, in the 3D view and in the nodes"
    bl_options = {'INTERNAL', 'UNDO'}
    name: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        obj = context.view_layer.objects.get(self.name)
        if obj is None or context.mode != 'OBJECT' or not obj.visible_get():
            return {'CANCELLED'}
        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        nodes.schedule()
        return {'FINISHED'}


class FLOW_OT_check(bpy.types.Operator):
    bl_idname = "flow_sim.check"
    bl_label = "Check Circuit"
    bl_description = "List the weak points: overvoltage, overcurrent, undervoltage, and what could fail. " \
                     "Calculates first if nothing is calculated yet"

    def invoke(self, context, _event):
        net = context.scene.flow_net
        if not net.summary and not net.live:
            finish(self, context)
        return context.window_manager.invoke_popup(self, width=420)

    def execute(self, _context):
        return {'FINISHED'}

    def draw(self, context):
        self.layout.label(text="Circuit Check")
        draw_findings(self.layout, context.scene.flow_net, 420)


def _field_name(role, key):
    return LABELS.get((role, key)) or FlowPart.bl_rna.properties[key].name


def _in_tree(context):
    space = context.space_data
    return space.type == 'NODE_EDITOR' and space.tree_type == nodes.TREE


GROUPS = (("Electricity", ('GENERATOR', 'BATTERY', 'SOLAR', 'CABLE', 'SWITCH', 'LOAD', 'MOTOR', 'LED', 'BUZZER', 'CELL')),
          ("Components", ('RESISTOR', 'CAPACITOR', 'INDUCTOR', 'DIODE', 'FUSE', 'RELAY', 'TRANSISTOR', 'POTENTIOMETER')),
          ("Sensors", ('SENSOR',)),
          ("Conversion", ('CONVERTER', 'INVERTER', 'RECTIFIER', 'PWM')),
          ("Fluid", ('SUPPLY', 'TANK', 'PIPE', 'PUMP', 'VALVE', 'DRAIN')))
NAMES = {role: label for role, label, _text in ROLES}


class FLOW_MT_selected(bpy.types.Menu):
    bl_idname = "FLOW_MT_selected"
    bl_label = "Selected Meshes As"

    def draw(self, _context):
        for _name, roles in GROUPS:
            for role in roles:
                self.layout.operator("flow_sim.node_selected", text=NAMES[role]).role = role
            self.layout.separator()


class FLOW_MT_examples(bpy.types.Menu):
    bl_idname = "FLOW_MT_examples"
    bl_label = "Examples"

    def draw(self, _context):
        draw_examples(self.layout)


def draw_examples(layout):
    for kind in examples.BUILD:
        layout.operator("flow_sim.example", text=kind.title().replace("Ac ", "AC ")).kind = kind
    for kind, (label, _build) in packs.examples().items():
        layout.operator("flow_sim.example", text=label).kind = kind


def draw_add_menu(self, context):
    if not _in_tree(context):
        return
    layout = self.layout
    layout.operator_context = 'INVOKE_REGION_WIN'
    for name, roles in GROUPS:
        col = layout.column()
        col.label(text=name)
        for role in roles:
            op = col.operator("flow_sim.place", text=NAMES[role], icon=grow.ICONS[role])
            op.FLOW_SIM_OT_node_add.role = role
        layout.separator()
    layout.menu("FLOW_MT_selected", icon='RESTRICT_SELECT_OFF')
    layout.menu("FLOW_MT_examples")


def draw_header(self, context):
    if _in_tree(context):
        row = self.layout.row(align=True)
        row.prop(context.scene.flow_net, "live", icon='PLAY', toggle=True)
        if context.scene.flow_net.live:
            row.operator("flow_sim.restart", text="", icon='FILE_REFRESH')
        row.operator("flow_sim.run", icon='FILE_TICK')
        row.operator("flow_sim.arrange", icon='SNAP_GRID')
        rows = check.rows(context.scene.flow_net)
        sub = row.row(align=True)
        sub.alert = bool(rows) and rows[0][0]
        sub.operator("flow_sim.check", text=f"Check: {len(rows)}" if rows else "Check", icon=
                     'CHECKMARK' if not rows else 'CANCEL' if rows[0][0] else 'ERROR')
        row.operator("flow_sim.step_down", icon='SORT_ASC')
        net = context.scene.flow_net
        row.operator("flow_sim.slow", icon='TIME', depress=net.slow)
        if net.slow:
            row.prop(net, "slow_seconds", text="Seconds")


def _twin(panel):
    """The same panel in the sidebar of the node editor."""
    name = panel.__name__.replace("_PT_", "_PT_node_")
    return type(name, (bpy.types.Panel,), {
        'bl_space_type': 'NODE_EDITOR', 'bl_region_type': 'UI', 'bl_idname': name,
        'bl_category': panel.bl_category, 'bl_label': panel.bl_label,
        'bl_options': getattr(panel, 'bl_options', set()), 'draw': panel.draw,
        **({'draw_header_preset': panel.draw_header_preset} if hasattr(panel, 'draw_header_preset')
           else {}),
        'poll': classmethod(lambda cls, context: _in_tree(context))})


class FlowPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    extensions: PointerProperty(type=extend.FlowExtensionSettings)
    updates: PointerProperty(type=updater.FlowUpdateSettings)
    add_tab: BoolProperty(name="Add the Sim Tab", default=True,
                          description="Put the Sim workspace in new files and in files with parts")

    auto_mesh: BoolProperty(name="Make Meshes for New Parts", default=True,
                            description="Give a part that you add from the menu, or by dragging a wire "
                                        "into empty space, its simple model. When off, it waits "
                                        "for your mesh")

    modules: StringProperty(name="Modules Folder", subtype='DIR_PATH', description="Where your saved modules are. Empty is a folder of its own beside Blender's settings. "
                            "Choose a shared folder to have them on several computers")
    parts_view: EnumProperty(name="Breadboard Parts", default='GRID', items=[
        ('GRID', "Grid", "Show the parts for the breadboard as 3D models"),
        ('LIST', "List", "Show the parts for the breadboard as a list")])
    scenery: EnumProperty(name="Background", default='AURORA', items=scenery.items(), update=scenery.redraw)
    scenery_moves: BoolProperty(name="Moving Colors", default=True, update=scenery.redraw,
                                description="Let the colors drift slowly. Turn it off to have a still picture")
    scenery_grid: FloatProperty(name="Grid", default=1.0, min=0, max=2, subtype='FACTOR', update=scenery.redraw, description="How strong the lines of the grid are")
    scenery_network: BoolProperty(name="Also in the Network", default=True, update=scenery.redraw,
                                  description="Show this background behind the nodes too. Turned off, the Network has the background of your Blender theme")

    pin_shows: EnumProperty(name="Pin Label Shows", options={'ENUM_FLAG'}, items=pin_label.items(), default=pin_label.PRESETS[1][3], update=scenery.redraw,
                            description="What the label shows when you point at a pin, a lead or a hole of the breadboard")
    pin_size: FloatProperty(name="Label Size", default=1.0, min=0.7, max=2.0, update=scenery.redraw, description="Size of the label")
    pin_digits: IntProperty(name="Voltage Digits", default=3, min=2, max=6, update=scenery.redraw, description="How many digits a voltage shows")

    def draw(self, _context):
        row = self.layout.row()
        row.operator("flow_sim.extensions", icon='PREFERENCES')
        row.operator("flow_sim.extensions", text="Updates", icon='IMPORT').page = updater.KEY
        updater.draw_notice(self.layout)
        self.layout.prop(self, "add_tab")
        self.layout.prop(self, "auto_mesh")
        self.layout.row().prop(self, "parts_view", expand=True)
        self.layout.prop(self, "modules")
        self.layout.prop(self, "scenery")
        row = self.layout.row()
        row.prop(self, "scenery_moves")
        row.prop(self, "scenery_grid", slider=True)
        self.layout.prop(self, "scenery_network")
        pin_label.draw_settings(self.layout.box())


CLASSES = (*sun.CLASSES, *field.CLASSES, *bench_make.CLASSES, *bench_view.CLASSES, FlowLink, FlowTie, FlowContent, FlowSource, FlowReaction, FlowChemical, FlowPart, FlowLook,
           *scope.CLASSES, *scope_view.CLASSES, *hover.CLASSES, *tags.CLASSES, *guide.CLASSES, *modules_view.CLASSES, *extend_view.CLASSES, *chem_view.CLASSES, *loads.CLASSES, *loads_view.CLASSES, FlowNet,
           FLOW_OT_run, FLOW_OT_restart, FLOW_OT_proof, FLOW_OT_proof_open,
           FLOW_OT_clear, FLOW_OT_set_role, FLOW_OT_link, FLOW_OT_list, FLOW_OT_starters,
           FLOW_MT_behavior, FLOW_OT_set_behavior, FLOW_OT_load_config, FLOW_OT_save_config,
           FLOW_OT_example, FLOW_OT_export, FLOW_OT_save_plan, FLOW_OT_load_plan, FLOW_OT_measure, FLOW_OT_add_model, FLOW_OT_use_model,
           FLOW_OT_style, FLOW_OT_save_style, FLOW_OT_remove_style, FLOW_OT_next_style,
           FLOW_OT_surprise, FLOW_OT_reset_style,
           FLOW_OT_select_part, FLOW_OT_check, stepdown.FLOW_OT_step_down, fix.FLOW_OT_fix, slow.FLOW_OT_slow,
           FLOW_PT_network, FLOW_PT_check, FLOW_PT_part, FLOW_PT_links,
           FLOW_PT_chemistry, FLOW_PT_structure, FLOW_PT_examples,
           FLOW_PT_look, FLOW_PT_color, FLOW_PT_tags, FLOW_PT_display,
           FLOW_MT_selected, FLOW_MT_examples, FLOW_MT_models, FLOW_MT_add_model,
           extend.FlowExtensionSettings, *updater.CLASSES, FlowPreferences, workspace.FLOW_OT_workspace)
CLASSES += tuple(_twin(c) for c in CLASSES if issubclass(c, FlowPanel))
CLASSES += (nodes.FlowSocketElectric, nodes.FlowSocketFluid) \
    + nodes.make_nodes(ROLES) + bench_nodes.CLASSES + nodes.OPERATORS
_handle = None
# Last: Blender updates every open tree while sockets and nodes are being registered,
# and crashes if the tree's own class is already there and has just been replaced.
CLASSES += (nodes.FlowNodeTree,)


def register():
    global _handle
    nodes.draw_node, bench_nodes.draw_node = draw_node, draw_bench_node
    guide.fill(ROLES, _field_name)
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.flow_part = PointerProperty(type=FlowPart)
    bpy.types.Object.flow_bench = PointerProperty(type=bench_make.FlowBench)
    bpy.types.Scene.flow_net = PointerProperty(type=FlowNet)
    if not bpy.app.background:
        _handle = bpy.types.SpaceView3D.draw_handler_add(draw_labels, (), 'WINDOW', 'POST_PIXEL')
    bpy.types.NODE_MT_add.append(draw_add_menu)
    bpy.types.VIEW3D_MT_add.append(draw_view_add_menu)
    bpy.types.NODE_HT_header.append(draw_header)
    nodes.start()
    anchor.start()
    leads.start()
    api.start()
    mend.start()
    fix.start()
    live.start()
    pace.start()
    scope.start()
    scope_view.start()
    hover.start()
    workspace.start()
    styles.start()
    tags.start()
    guide.start()
    modules_view.start()
    extend_view.start()
    chem_view.start()
    loads.start()
    loads_view.start()
    bench_view.start()
    extend.start()
    updater.start()


def unregister():
    global _handle
    updater.stop()
    extend.stop()
    bench_view.stop()
    loads_view.stop()
    loads.stop()
    chem_view.stop()
    extend_view.stop()
    modules_view.stop()
    guide.stop()
    tags.stop()
    styles.stop()
    workspace.stop()
    hover.stop()
    scope_view.stop()
    scope.stop()
    live.stop()
    fix.stop()
    mend.stop()
    anchor.stop()
    api.stop()
    pace.stop()
    leads.stop()
    nodes.stop()
    bpy.types.NODE_HT_header.remove(draw_header)
    bpy.types.VIEW3D_MT_add.remove(draw_view_add_menu)
    bpy.types.NODE_MT_add.remove(draw_add_menu)
    if _handle:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    del bpy.types.Scene.flow_net
    del bpy.types.Object.flow_part
    del bpy.types.Object.flow_bench
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
