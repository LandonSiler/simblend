# SPDX-License-Identifier: GPL-3.0-or-later
"""Real parts for the Parts Guide: what their makers' data sheets say, and where the simulation differs.

README.md lists the sources. Take numbers and leg orders from a data sheet, not from memory: people buy and wire from this.
"""
from collections import namedtuple

from . import boards

# part: the real one that the numbers and the pinout belong to. specs: ((name, value), ...). others: other real ones.
# here: where the simulation uses something else. maker: whose data sheet it is, or "" for a part that is generic
Sheet = namedtuple('Sheet', "part specs others here maker")

SHEETS = {
    # ---- parts of the network that also have a place on the breadboard
    'RESISTOR': Sheet(
        "Yageo CFR-25, carbon film",
        (("Power", "0.25 W up to 70 °C"), ("Values", "1 ohm to 10M ohm"), ("Tolerance", "2% or 5%"), ("Body", "6.3 x 2.4 mm"),
         ("Package", "Leaded, axial")),
        ("CFR-25JT-52-220R is 220 ohm", "CFR-25JT-52-330R is 330 ohm", "CFR-25JT-52-10R is 10 ohm"),
        ("On the breadboard it is rated for 0.25 W. In the network its rating follows the size of the mesh",), "Yageo"),
    'CAPACITOR': Sheet(
        "Nichicon UVR1E101MED, electrolytic",
        (("Capacitance", "100 uF, ±20%"), ("Rated voltage", "25 V"), ("Ripple current", "190 mA"),
         ("Life", "2,000 h at 85 °C"), ("Can", "6.3 x 11 mm"), ("Lead spacing", "2.5 mm")),
        ("Rubycon 25TWL100KEFC6.3X11 replaces it, because the Nichicon is discontinued",),
        ("No ripple current limit. Voltage and polarity are checked",), "Nichicon, through RS"),
    'INDUCTOR': Sheet(
        "Bourns RLB0914-102KL",
        (("Inductance", "1 mH, ±10%"), ("Resistance", "2.1 ohm maximum"), ("Maximum current", "0.3 A"),
         ("Body", "8.7 x 12 mm"), ("Lead spacing", "5 mm")),
        (), ("The breadboard inductor is slightly better: 1 ohm and 0.5 A. Change that in its settings",), "Bourns"),
    'DIODE': Sheet(
        "onsemi 1N4001 to 1N4007, silicon",
        (("Current", "1 A"), ("Forward voltage", "0.93 V typical, 1.1 V maximum, at 1 A"), ("Surge current", "30 A"),
         ("Reverse voltage, 1N4001", "50 V"), ("Reverse voltage, 1N4007", "1,000 V"), ("Package", "Axial, a band marks the cathode")),
        ("1N4001 is sufficient at breadboard voltages", "1N4007 for up to 1,000 V"),
        ("Constant forward voltage of 0.7 V, or 0.4 V as a Schottky type",), "onsemi"),
    'FUSE': Sheet(
        "Littelfuse 0217.500, glass, fast",
        (("Rated current", "0.5 A"), ("Rated voltage", "250 V"), ("At 0.75 A", "Holds for at least an hour"),
         ("At 1.05 A", "Opens within 30 minutes"), ("Resistance", "0.21 ohm"), ("Size", "5 x 20 mm, needs a holder")),
        (), ("Uses a simplified thermal model, so its opening times differ from the time-current curve of a real one",), "Littelfuse"),
    'POTENTIOMETER': Sheet(
        "Bourns 3386, a small trimmer",
        (("Power", "0.5 W up to 85 °C"), ("Values", "10 ohm to 2M ohm"), ("Tolerance", "10%"), ("Rotation", "280°"),
         ("Pin spacing", "2.54 mm, pin 2 is the wiper")),
        ("Alps Alpine RK09K1130AP5, 10k ohm, has a shaft for a knob and is rated for only 0.05 W",),
        ("Warns above 0.5 W. Small rotary types are rated ten times lower",), "Bourns"),
    'LED': Sheet(
        "Vishay TLUR5400, red, 5 mm",
        (("Forward voltage", "2 V typical, 3 V maximum, at 20 mA"), ("Maximum current", "20 mA"), ("Reverse voltage", "6 V maximum"),
         ("Viewing angle", "±30°"), ("Lead spacing", "2.54 mm")),
        ("TLUR5401 is another red one of the same series",),
        ("Forward voltage: red 2.0 V, yellow 2.1 V, green 2.2 V, blue and white 3.2 V",), "Vishay"),
    'CELL': Sheet(
        "Two electrodes, no single product",
        (("Splitting water", "1.23 V at least, about 1.8 to 2 V in practice"), ("Zinc and copper in acid", "about 0.7 to 1 V"),
         ("Zinc and copper with a salt bridge", "1.10 V")),
        (), ("The extra volts that gas takes on each material are estimates", "Electrodes do not wear out"), "Electrode potentials: CRC Handbook"),
    'BUZZER': Sheet(
        "Same Sky CMI-1295-0585T, active",
        (("Supply voltage", "5 V nominal, 4 to 7 V"), ("Current", "30 mA"), ("Resonant frequency", "2,300 Hz"), ("Sound pressure", "85 dB at 10 cm"),
         ("Size", "12 x 9.5 mm")),
        ("Look for \"indicator\" or \"active\". A passive transducer such as the TDK PS1240 is silent on constant DC",),
        (), "Same Sky, once CUI"),
    'MOTOR': Sheet(
        "Pololu 1117, size 130, brushed",
        (("Supply voltage", "3 to 12 V"), ("No-load current", "70 mA at 6 V"), ("Stall current", "800 mA at 6 V"),
         ("Speed", "11,500 rpm at 6 V, no load"), ("Shaft", "2 mm")),
        ("Mabuchi FA-130 for 3 V: 150 mA no-load, 2.1 A stall current",),
        ("Draws its rated current, and more only during startup",), "Pololu"),
    'RELAY': Sheet(
        "Songle SRD-05VDC-SL-C",
        (("Coil", "5 V, 70 ohm, 71 mA"), ("Pull-in voltage", "3.75 V maximum"), ("Drop-out voltage", "0.5 V minimum"),
         ("Maximum coil voltage", "6.5 V"), ("Contact rating", "10 A at 250 V AC")),
        (), ("Pulls in at 3.5 V and drops out at 1.5 V", "The real one has a fifth pin, NC (normally closed), connected to COM while the coil is off"),
        "Songle"),
    'SWITCH': Sheet(
        "E-Switch 100SP1T1B1M1QEH, toggle",
        (("Contact rating", "5 A at 120 V AC or 28 V DC"), ("Type", "SPDT, on-on (single pole, double throw)"), ("Panel cutout", "6.35 mm")),
        ("Omron B3F-1000 is a small push button, up to 50 mA",),
        ("No current limit",), "E-Switch, through DigiKey"),
    # ---- parts that only the network has
    'GENERATOR': Sheet(
        "Mean Well LRS-150-12, power supply",
        (("Output", "12 V DC, 12.5 A, 150 W"), ("Input", "85 to 132 V or 170 to 264 V AC")),
        (), ("Constant voltage up to the current limit that you set",), "Mean Well, through Octopart"),
    'BATTERY': Sheet(
        "Depends on the technology",
        (("Renogy RNG-BATT-AGM12-100", "Lead-acid, 12 V, 100 Ah"), ("Battle Born BB10012", "LiFePO4, 12 V, 100 Ah"),
         ("Energizer E91", "Alkaline, AA, 1.5 V")),
        (), ("Capacity follows from the chemistry and the size of the mesh",), "the makers"),
    'SOLAR': Sheet(
        "Renogy RNG-100D-SS, 100 W",
        (("Maximum power point", "18.6 V and 5.38 A"), ("Open-circuit voltage", "22.3 V"), ("Short-circuit current", "5.86 A"),
         ("Efficiency", "18.3%"), ("Size", "42.4 x 20 x 1.4 in"), ("Maximum series fuse", "15 A")),
        (), ("Efficiency of 22%, like a newer panel. Derate it with its power rating",), "Renogy"),
    'CABLE': Sheet(
        "Southwire THHN, copper",
        (("14 AWG", "15 A breaker, 2.63 ohm per 1,000 ft"), ("12 AWG", "20 A breaker, 1.66 ohm per 1,000 ft"),
         ("10 AWG", "30 A breaker, 1.04 ohm per 1,000 ft")),
        ("115790 is 14 AWG solid, black", "115873 is 12 AWG solid, black", "115956 is 10 AWG solid, black"),
        ("Calculates resistance from metal, length and diameter",), "Southwire"),
    'TRANSISTOR': Sheet(
        "Two common ones",
        (("BC547B, NPN", "45 V, 0.1 A"), ("IRLZ44N, MOSFET", "55 V, 47 A with a heat sink")),
        ("See their own pages for full specifications and pinouts",),
        ("NPN: 0.6 A and a gain of 100, like the stronger 2N2222", "MOSFET: 30 A"), "onsemi and Infineon"),
    'CONVERTER': Sheet(
        "Texas Instruments LM2596, step-down (buck)",
        (("Input voltage", "4.5 to 40 V"), ("Output voltage", "3.3, 5 or 12 V, or 1.2 to 37 V with the ADJ type"), ("Output current", "3 A maximum"),
         ("Switching frequency", "150 kHz")),
        (), ("Steps up as well as down. Its power rating follows the size of the mesh",), "Texas Instruments"),
    'PWM': Sheet(
        "A MOSFET with a driver, not a single component",
        (("Switch", "Such as the IRLZ44N"), ("Signal", "From a pin of an Arduino or ESP, or a timer chip")),
        (), ("One part here, with an ideal switch",), ""),
    'INVERTER': Sheet(
        "Victron Phoenix 12/500, 120 V",
        (("Input voltage", "9.2 to 17 V DC"), ("Continuous output", "500 VA"), ("Peak output", "900 W"), ("Efficiency", "90% maximum"),
         ("No-load consumption", "6 W")),
        ("PIN125010510 is its order number. It is an older model",), (), "Victron, and Solar-Electric"),
    'RECTIFIER': Sheet(
        "GeneSiC KBPC3510, bridge of four diodes",
        (("Forward current", "35 A at 55 °C case temperature"), ("Reverse voltage", "1,000 V"), ("Forward voltage per diode", "1.1 V at 17.5 A"),
         ("Surge current", "400 A")),
        ("Two diodes always conduct, so the total drop is twice the forward voltage",), (), "GeneSiC"),
    'LOAD': Sheet(
        "Any device that consumes power",
        (("Where to look", "The nameplate lists the rated voltage and the power or current"),),
        (), ("Constant resistance, from its rated voltage and power",), ""),
    'SENSOR': Sheet(
        "Five kinds, each with a page of its own",
        (("Temperature", "TMP36"), ("Light", "GL5528"), ("Distance", "GP2Y0A21YK0F"), ("Motion", "HC-SR501"), ("Soil", "SEN0193")),
        (), ("You set the measured value, and it outputs the voltage the real one would",), "each maker"),
    'MCU': Sheet(
        "Eight boards, each with a page of its own",
        (("5 V pins", "Uno, Nano, Mega"), ("3.3 V pins", "Every ESP32 and ESP8266 board")),
        (), ("Runs a rule for each pin, or your own code",), "Arduino and Espressif"),
    'SUPPLY': Sheet(
        "A city line or a well, so it has no part number",
        (("Where to look", "Screw a pressure gauge on a hose tap, and time how fast a bucket fills"),),
        (), ("Holds its pressure up to its maximum flow rate",), ""),
    'TANK': Sheet(
        "Rubbermaid FG424288BLA, stock tank",
        (("Holds", "100 gal"), ("Size", "53 x 31 x 25 in"), ("Material", "Structural foam")),
        (), ("Takes the volume of your mesh",), "Rubbermaid"),
    'PIPE': Sheet(
        "Charlotte Pipe, PVC Schedule 40",
        (("1/2 in", "0.62 in inside, 600 psi"), ("3/4 in", "0.82 in inside, 480 psi"), ("1 in", "1.05 in inside, 450 psi"),
         ("2 in", "2.07 in inside, 280 psi")),
        ("The pressures hold at 73 °F. Warm pipes stand less, and so do fittings",),
        ("Takes the inside from your mesh. It never bursts",), "Charlotte Pipe"),
    'PUMP': Sheet(
        "Shurflo 2088-554-144, diaphragm",
        (("Supply voltage", "12 V DC"), ("Flow", "3.5 gpm with nothing in the way"), ("At 20 psi", "2.1 gpm and 5.0 A"),
         ("At 40 psi", "1.1 gpm and 5.0 A"), ("Shuts off at", "45 psi"), ("Runs", "With pauses, or it gets too hot")),
        (), ("Runs without pauses and needs no cable",), "Shurflo"),
    'VALVE': Sheet(
        "Spears utility ball valve, PVC",
        (("Pressure", "150 psi at 73 °F"), ("Ends", "Glued sockets")),
        ("2622-005 is 1/2 in", "2622-007 is 3/4 in", "2622-010 is 1 in"), (), "Spears"),
    'DRAIN': Sheet(
        "Only a hole, so it has no part number",
        (("Where to look", "Measure the width of the opening"),), (), (), ""),
    # ---- the breadboard
    'BREADBOARD': Sheet(
        "BusBoard BB830",
        (("Holes", "830"), ("Stands", "36 V and 2 A"), ("Wires that fit", "21 to 26 AWG, 0.4 to 0.7 mm"), ("Size", "165 x 55 mm")),
        (), ("Joins without any resistance and has no limit of its own", "Some real ones split the rails in the middle"), "BusBoard"),
    'JUMPER': Sheet(
        "Adafruit 758, set of 40",
        (("Wire", "28 AWG, 7 strands"), ("Length", "150 mm"), ("Ends", "Pins for 2.54 mm holes")),
        (), ("Warns above 2 A. The maker names no limit",), "Adafruit"),
    'TERMINAL': Sheet(
        "Phoenix Contact 1935161, PT 1,5/2-5,0-H",
        (("Current", "17.5 A"), ("Wire", "0.2 to 2.5 mm², 26 to 14 AWG"), ("Bare end", "5 mm"), ("Pins", "2, 5 mm apart, 1 mm thick"),
         ("Tighten to", "0.35 to 0.4 Nm")),
        (), ("One pin per terminal, with a warning above the 2 A limit of the breadboard", "1 mm pins are a tight fit in a real breadboard"),
        "Phoenix Contact"),
    'LEVEL': Sheet(
        "DFRobot KIT0139, submersible",
        (("Range", "0 to 5 m of water"), ("Transmitter supply", "12 to 36 V"), ("Transmitter output", "4 to 20 mA"),
         ("Converter board", "3.3 to 5.5 V, analog voltage output"), ("Cable", "5 m"), ("Ingress protection", "IP68")),
        (), ("Its range always matches the tank, with 0.5 to 4.5 V output at 5 V", "It needs only the breadboard supply"), "DFRobot"),
    'FLOW': Sheet(
        "DFRobot SEN0550, G1/2",
        (("Supply voltage", "3.5 to 24 V"), ("Supply current", "10 mA maximum"), ("Range", "30 to 1,200 L/h"), ("Output", "150 pulses per litre"),
         ("Maximum pressure", "1.2 MPa, 174 psi"), ("Maximum temperature", "80 °C")),
        ("YF-S201 is a common low-cost type, 1 to 30 L/min",),
        ("Analog output in place of pulses, 0.5 to 4.5 V at 5 V",), "DFRobot"),
    'PRESSURE': Sheet(
        "DFRobot SEN0257",
        (("Supply voltage", "5 V"), ("Supply current", "2.8 mA"), ("Range", "0 to 1.6 MPa, 232 psi"), ("Output", "0.5 to 4.5 V"),
         ("Burst pressure", "3 MPa, 435 psi"), ("Thread", "G1/4, with a G1/2 adapter"), ("Ingress protection", "IP68")),
        (), ("You set its range, 30 psi by default. It also runs from 3.3 V",), "DFRobot"),
    'PH': Sheet(
        "DFRobot SEN0161-V2",
        (("Supply voltage", "3.3 to 5.5 V"), ("Output", "0 to 3.0 V"), ("Range", "pH 0 to 14"), ("Accuracy", "±0.1 at 25 °C"),
         ("Water temperature", "5 to 60 °C"), ("Response time", "under 2 minutes"), ("Probe connector", "BNC")),
        ("SEN0169-V2 is the industrial probe, for water that it stays in",),
        ("Responds at once. Typical values of 1.5 V at pH 7 and 0.18 V for each pH below that. A real one is calibrated with buffers",), "DFRobot"),
    'PROBE': Sheet(
        "Texas Instruments LM35, in a sealed steel probe",
        (("Supply voltage", "4 to 30 V"), ("Supply current", "60 uA typical"), ("Output", "10 mV per °C"), ("Accuracy", "0.5 °C at 25 °C"),
         ("Range", "-55 to 150 °C")),
        ("The DS18B20 is common in steel probes too, but it sends a digital signal",), ("Needs more than 4 V, so give it 5 V",), "Texas Instruments"),
    'SALT': Sheet(
        "DFRobot DFR0300, K = 1",
        (("Supply voltage", "3.0 to 5.0 V"), ("Output", "0 to 3.4 V"), ("Range", "0 to 20 mS/cm, best from 1 to 15"), ("Accuracy", "±5% of full scale"),
         ("Water temperature", "0 to 40 °C"), ("Probe connector", "BNC")),
        ("A probe with K = 10 suits brine and sea water",), ("Linear from 0 to 3.4 V. A real one is calibrated with a test solution",), "DFRobot"),
    'PUSHBUTTON': Sheet(
        "Omron B3F-1000",
        (("Contact rating", "1 to 50 mA at 5 to 24 V DC"), ("Resistance", "0.1 ohm maximum"), ("Size", "6 x 6 x 4.3 mm"),
         ("Actuation force", "0.98 N, about 100 g"), ("Lifetime", "1,000,000 operations"), ("Contact bounce", "5 ms maximum")),
        (), ("Ideal contacts, with no current limit and no bounce",), "Omron"),
    'BULB': Sheet(
        "W1212, 6 V",
        (("Current", "200 mA, 180 to 220 mA"), ("Power", "1.2 W"), ("Lifetime", "15,000 hours"), ("Base", "BA9s, needs a socket")),
        (), ("Draws 0.2 A from the start. A real bulb has a high inrush current",), "a data sheet at Farnell"),
    'NPN': Sheet(
        "onsemi BC547B, TO-92",
        (("Maximum voltage", "45 V"), ("Maximum current", "100 mA"), ("Power dissipation", "625 mW"), ("Current gain (hFE)", "200 to 450"),
         ("Pinout", "1 collector, 2 base, 3 emitter")),
        ("2N3904 has the reverse pinout, E B C: 40 V, 200 mA",
         "2N2222 types differ by maker, so read the sheet of yours"),
        ("Rated for 0.6 A with a gain of 100, like a 2N2222. Stay below 0.1 A if you buy a BC547",), "onsemi"),
    'MOSFET': Sheet(
        "Infineon IRLZ44N, TO-220",
        (("Maximum voltage", "55 V"), ("Maximum current", "47 A with a heat sink"), ("Gate threshold", "1 to 2 V"),
         ("Maximum gate voltage", "16 V"), ("On-resistance", "0.025 ohm at 5 V gate voltage"), ("Pinout", "Gate, drain, source")),
        ("Choose a logic-level type. Others may need 10 V gate voltage",),
        ("Warns above 20 V on the gate and above 30 A",), "Infineon"),
    'TMP36': Sheet(
        "Analog Devices TMP36GT9Z, TO-92",
        (("Supply voltage", "2.7 to 5.5 V"), ("Supply current", "Less than 0.05 mA"), ("Output at 25 °C", "0.75 V"), ("Sensitivity", "10 mV per °C"),
         ("Range", "-40 to 125 °C"), ("Accuracy", "±3 °C")),
        (), (), "Analog Devices"),
    'LDR': Sheet(
        "GL5528, a light-dependent resistor",
        (("Maximum ratings", "150 V and 100 mW"), ("Peak wavelength", "540 nm, green"), ("Operating range", "-30 to 70 °C")),
        ("On a module with a 10k ohm resistor, it has a voltage output",),
        ("Assumes 15k ohm at 10 lux. Real ones have a wide tolerance",), "GL55 series"),
    'SHARP': Sheet(
        "Sharp GP2Y0A21YK0F, infrared",
        (("Supply voltage", "4.5 to 5.5 V"), ("Supply current", "30 mA typical, 40 mA maximum"), ("Range", "10 to 80 cm, 4 to 31 in"),
         ("Output at 80 cm", "0.4 V"), ("Size", "29.5 x 13 x 13.5 mm")),
        (), ("Below 4 in the output stays at its maximum. The real one falls again there",), "Sharp"),
    'PIR': Sheet(
        "HC-SR501",
        (("Supply voltage", "5 to 20 V"), ("Supply current", "0.065 mA"), ("Output", "3.3 V on motion"), ("Detection range", "3 to 7 m, about 110°"),
         ("Hold time", "About 3 s to 5 min, adjustable"), ("Size", "32 x 24 mm")),
        ("Made by many manufacturers, with slightly different specifications",),
        ("Works from 4.5 V, with no hold time",), "module guides, there is no single maker"),
    'SOIL': Sheet(
        "DFRobot SEN0193, capacitive",
        (("Supply voltage", "3.3 to 5.5 V"), ("Supply current", "5 mA"), ("Output", "0 to 3.0 V, lower when wetter"), ("Connector", "PH2.0, 3 pins"),
         ("Size", "98 x 23 mm")),
        (), ("Outputs 2.8 V dry to 1.2 V wet. Calibrate your own in air and in water",), "DFRobot"),
    'BENCHSUPPLY': Sheet(
        "Any adjustable lab supply",
        (("Look for", "0 to 30 V with an adjustable current limit"),),
        (), ("Current limit of 1 A, adjustable in its settings",), ""),
    'BLOCK9V': Sheet(
        "Energizer 522, alkaline",
        (("Nominal voltage", "9 V"), ("IEC and ANSI size", "6LR61, 1604A or PP3"), ("Size", "48.5 x 26.5 mm wide"), ("Weight", "46 g"), ("Terminals", "Snap connectors")),
        (), ("4.5 Wh, about 500 mAh, with 1.7 ohm internal resistance",), "Energizer"),
    'FOURAA': Sheet(
        "Four Energizer E91, alkaline",
        (("Nominal voltage", "4 x 1.5 V in series, 6 V"), ("IEC and ANSI size", "AA, LR6 or 15A"), ("Internal resistance", "0.15 to 0.3 ohm per cell when fresh"),
         ("Each cell", "14.5 x 50.5 mm")),
        (), ("15 Wh, with 0.6 ohm internal resistance",), "Energizer"),
    'LIPO': Sheet(
        "Adafruit 2011, 2,000 mAh",
        (("Nominal voltage", "3.7 V, 4.2 V fully charged"), ("Cutoff voltage", "3.0 V"), ("Charge current", "0.4 A, 2 A maximum"), ("Discharge current", "2 A maximum")),
        (), ("7.4 Wh, initially charged to 80%",), "Adafruit"),
}

ORDER_NUMBERS = {'UNO': "Arduino A000066", 'NANO': "Arduino A000005", 'MEGA': "Arduino A000067", 'ESP32C': "Espressif ESP32-DevKitC V4"}


def _board(key):
    b = boards.BOARDS[key]
    free = [p for p in b.pins if p.gpio is not None]
    rows = [("Chip", b.chip), ("Logic level", f"{b.logic:g} V"),
            ("Current per pin", f"{b.usual * 1000:.0f} mA" + (f", {b.most * 1000:.0f} mA absolute maximum" if b.most > b.usual else "")),
            ("Usable pins", f"{len({p.gpio for p in free})}, of which {len({p.gpio for p in free if 'A' in p.caps})} are analog inputs"),
            ("USB", f"5 V, {b.usb_amps * 1000:.0f} mA"), ("Board current", f"About {b.draw * 1000:.0f} mA")]
    if b.vin:
        rows.insert(2, ("Battery on VIN", f"{b.vin[0]:g} to {b.vin[1]:g} V"))
    return Sheet(ORDER_NUMBERS.get(key, b.label), tuple(rows), () if key in ORDER_NUMBERS else ("Many makers build it, so compare the print on yours",),
                 ("What it draws by itself and what its 3.3 V pin can give are estimates",),
                 "Arduino" if b.logic == 5 else "Espressif" if key == 'ESP32C' else "guides in the README")


SHEETS.update({key: _board(key) for key in boards.BOARDS})
