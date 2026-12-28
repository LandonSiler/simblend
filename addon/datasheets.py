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
        ("On the breadboard it stands 0.25 W. In the network it follows the size of the mesh",), "Yageo"),
    'CAPACITOR': Sheet(
        "Nichicon UVR1E101MED, electrolytic",
        (("Capacitance", "100 uF, give or take 20%"), ("Highest volts", "25 V"), ("Ripple current", "190 mA"),
         ("Life", "2,000 h at 85 °C"), ("Can", "6.3 x 11 mm"), ("Legs", "2.5 mm apart")),
        ("Rubycon 25TWL100KEFC6.3X11 takes its place, because the Nichicon is no longer made",),
        ("No ripple limit. The volts and the direction are checked",), "Nichicon, through RS"),
    'INDUCTOR': Sheet(
        "Bourns RLB0914-102KL",
        (("Inductance", "1 mH, give or take 10%"), ("Resistance", "2.1 ohm at most"), ("Highest current", "0.3 A"),
         ("Body", "8.7 x 12 mm"), ("Legs", "5 mm apart")),
        (), ("The coil on the breadboard is a little better: 1 ohm and 0.5 A. Change that in its settings",), "Bourns"),
    'DIODE': Sheet(
        "onsemi 1N4001 to 1N4007, silicon",
        (("Current", "1 A"), ("Volts it uses up", "0.93 V, 1.1 V at most, at 1 A"), ("Short surge", "30 A"),
         ("Blocks, 1N4001", "50 V"), ("Blocks, 1N4007", "1,000 V"), ("Package", "Axial, a band marks the cathode")),
        ("1N4001 is enough at breadboard volts", "1N4007 for up to 1,000 V"),
        ("Uses up a steady 0.7 V, or 0.4 V as a Schottky type",), "onsemi"),
    'FUSE': Sheet(
        "Littelfuse 0217.500, glass, fast",
        (("Current", "0.5 A"), ("Volts", "250 V"), ("At 0.75 A", "Holds for at least an hour"),
         ("At 1.05 A", "Opens within 30 minutes"), ("Resistance", "0.21 ohm"), ("Size", "5 x 20 mm, needs a holder")),
        (), ("Heats up and opens by a simple rule, so its times differ from the curve of a real one",), "Littelfuse"),
    'POTENTIOMETER': Sheet(
        "Bourns 3386, a small trimmer",
        (("Power", "0.5 W up to 85 °C"), ("Values", "10 ohm to 2M ohm"), ("Tolerance", "10%"), ("Turns", "280°"),
         ("Legs", "2.54 mm apart, number 2 is the slider")),
        ("Alps Alpine RK09K1130AP5, 10k ohm, has a shaft for a knob and stands only 0.05 W",),
        ("Warns above 0.5 W. A small knob type stands ten times less",), "Bourns"),
    'LED': Sheet(
        "Vishay TLUR5400, red, 5 mm",
        (("Volts", "2 V, 3 V at most, at 20 mA"), ("Highest current", "20 mA"), ("Backwards", "Stands 6 V"),
         ("Beam", "30° to each side"), ("Legs", "2.54 mm apart")),
        ("TLUR5401 is another red one of the same series",),
        ("Red uses 2.0 V, yellow 2.1 V, green 2.2 V, blue and white 3.2 V",), "Vishay"),
    'BUZZER': Sheet(
        "Same Sky CMI-1295-0585T, beeps by itself",
        (("Volts", "5 V, works from 4 to 7 V"), ("Current", "30 mA"), ("Tone", "2,300 Hz"), ("Loudness", "85 dB at 10 cm"),
         ("Size", "12 x 9.5 mm")),
        ("Look for \"indicator\" or \"active\". A bare transducer such as the TDK PS1240 stays silent on steady DC",),
        (), "Same Sky, once CUI"),
    'MOTOR': Sheet(
        "Pololu 1117, size 130, brushed",
        (("Volts", "3 to 12 V"), ("Current, no load", "70 mA at 6 V"), ("Current, held still", "800 mA at 6 V"),
         ("Speed", "11,500 turns a minute at 6 V"), ("Shaft", "2 mm")),
        ("Mabuchi FA-130 for 3 V: 150 mA with no load, 2.1 A when held still",),
        ("Draws what its volts and watts say, and more only while it starts",), "Pololu"),
    'RELAY': Sheet(
        "Songle SRD-05VDC-SL-C",
        (("Coil", "5 V, 70 ohm, 71 mA"), ("Closes by", "3.75 V at the latest"), ("Lets go by", "0.5 V at the latest"),
         ("Coil stands", "6.5 V"), ("Contacts", "10 A at 250 V AC")),
        (), ("Closes at 3.5 V and lets go at 1.5 V", "The real one has a fifth leg, NC, that is joined to COM while the relay rests"),
        "Songle"),
    'SWITCH': Sheet(
        "E-Switch 100SP1T1B1M1QEH, toggle",
        (("Contacts", "5 A at 120 V AC or 28 V DC"), ("Kind", "One way or the other, on and on"), ("Hole in the panel", "6.35 mm")),
        ("Omron B3F-1000 is a small push button, up to 50 mA",),
        ("Carries any current",), "E-Switch, through DigiKey"),
    # ---- parts that only the network has
    'GENERATOR': Sheet(
        "Mean Well LRS-150-12, power supply",
        (("Gives", "12 V DC, 12.5 A, 150 W"), ("Takes", "85 to 132 V or 170 to 264 V AC")),
        (), ("Holds its volts up to Max Amps, whatever you set",), "Mean Well, through Octopart"),
    'BATTERY': Sheet(
        "Depends on the technology",
        (("Renogy RNG-BATT-AGM12-100", "Lead-acid, 12 V, 100 Ah"), ("Battle Born BB10012", "LiFePO4, 12 V, 100 Ah"),
         ("Energizer E91", "Alkaline, AA, 1.5 V")),
        (), ("Takes the capacity from the technology and the size of the mesh",), "the makers"),
    'SOLAR': Sheet(
        "Renogy RNG-100D-SS, 100 W",
        (("Best volts and amps", "18.6 V and 5.38 A"), ("Open volts", "22.3 V"), ("Shorted", "5.86 A"),
         ("Efficiency", "18.3%"), ("Size", "42.4 x 20 x 1.4 in"), ("Fuse in line", "15 A at most")),
        (), ("Turns 22% of the light into power, like a newer panel. Turn it down with its watts setting",), "Renogy"),
    'CABLE': Sheet(
        "Southwire THHN, copper",
        (("14 AWG", "15 A breaker, 2.63 ohm per 1,000 ft"), ("12 AWG", "20 A breaker, 1.66 ohm per 1,000 ft"),
         ("10 AWG", "30 A breaker, 1.04 ohm per 1,000 ft")),
        ("115790 is 14 AWG solid, black", "115873 is 12 AWG solid, black", "115956 is 10 AWG solid, black"),
        ("Works out the resistance from metal, length and thickness",), "Southwire"),
    'TRANSISTOR': Sheet(
        "Two common ones",
        (("BC547B, NPN", "45 V, 0.1 A"), ("IRLZ44N, MOSFET", "55 V, 47 A when cooled well")),
        ("Their own pages have all the numbers and the legs",),
        ("NPN: 0.6 A and a gain of 100, like the stronger 2N2222", "MOSFET: 30 A"), "onsemi and Infineon"),
    'CONVERTER': Sheet(
        "Texas Instruments LM2596, step down",
        (("Takes", "4.5 to 40 V"), ("Gives", "3.3, 5 or 12 V, or 1.2 to 37 V with the ADJ type"), ("Current", "3 A at most"),
         ("Switches", "150,000 times a second")),
        (), ("Goes up as well as down. The watts follow the size of the mesh",), "Texas Instruments"),
    'PWM': Sheet(
        "Not one part, but a MOSFET that something switches",
        (("Switch", "Such as the IRLZ44N"), ("Signal", "From a pin of an Arduino or ESP, or a timer chip")),
        (), ("One part here, with a perfect switch inside",), ""),
    'INVERTER': Sheet(
        "Victron Phoenix 12/500, 120 V",
        (("Takes", "9.2 to 17 V DC"), ("Gives", "500 VA"), ("Short peak", "900 W"), ("Efficiency", "90% at best"),
         ("Draws while idle", "6 W")),
        ("PIN125010510 is its order number. It is an older model",), (), "Victron, and Solar-Electric"),
    'RECTIFIER': Sheet(
        "GeneSiC KBPC3510, bridge of four diodes",
        (("Current", "35 A, case kept at 55 °C"), ("Blocks", "1,000 V"), ("Each diode uses up", "1.1 V at 17.5 A"),
         ("Short surge", "400 A")),
        ("Two diodes are always in the way, so count twice the volts",), (), "GeneSiC"),
    'LOAD': Sheet(
        "Anything that uses power",
        (("Where to look", "The label on the device lists its volts, and its watts or amps"),),
        (), ("Keeps the ohms that its volts and watts give",), ""),
    'SENSOR': Sheet(
        "Five kinds, each with a page of its own",
        (("Temperature", "TMP36"), ("Light", "GL5528"), ("Distance", "GP2Y0A21YK0F"), ("Motion", "HC-SR501"), ("Soil", "SEN0193")),
        (), ("You set what it reads, and it gives the volts that the real one would",), "each maker"),
    'MCU': Sheet(
        "Eight boards, each with a page of its own",
        (("5 V pins", "Uno, Nano, Mega"), ("3.3 V pins", "Every ESP32 and ESP8266 board")),
        (), ("Rules for each pin instead of a program",), "Arduino and Espressif"),
    'SUPPLY': Sheet(
        "A city line or a well, so it has no part number",
        (("Where to look", "Screw a pressure gauge on a hose tap, and time how fast a bucket fills"),),
        (), ("Holds its pressure up to Max Flow",), ""),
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
        (("Volts", "12 V DC"), ("Flow", "3.5 gpm with nothing in the way"), ("At 20 psi", "2.1 gpm and 5.0 A"),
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
    'PUSHBUTTON': Sheet(
        "Omron B3F-1000",
        (("Switches", "1 to 50 mA at 5 to 24 V DC"), ("Resistance", "0.1 ohm at most"), ("Size", "6 x 6 x 4.3 mm"),
         ("Push", "0.98 N, about 100 g"), ("Lasts", "1,000,000 presses"), ("Bounces for", "5 ms at most")),
        (), ("Carries any current and never bounces",), "Omron"),
    'BULB': Sheet(
        "W1212, 6 V",
        (("Current", "200 mA, 180 to 220 mA"), ("Power", "1.2 W"), ("Lasts", "15,000 hours"), ("Base", "BA9s, needs a socket")),
        (), ("Takes 0.2 A at once. A real bulb draws several times that while it is cold",), "a data sheet at Farnell"),
    'NPN': Sheet(
        "onsemi BC547B, TO-92",
        (("Highest volts", "45 V"), ("Highest current", "100 mA"), ("Heat", "625 mW"), ("Gain", "200 to 450"),
         ("Legs", "1 collector, 2 base, 3 emitter")),
        ("2N3904 runs the other way round, E B C: 40 V, 200 mA",
         "2N2222 types differ by maker, so read the sheet of yours"),
        ("Stands 0.6 A with a gain of 100, like a 2N2222. Stay below 0.1 A if you buy a BC547",), "onsemi"),
    'MOSFET': Sheet(
        "Infineon IRLZ44N, TO-220",
        (("Highest volts", "55 V"), ("Highest current", "47 A when cooled well"), ("Gate starts at", "1 to 2 V"),
         ("Gate stands", "16 V"), ("Resistance", "0.025 ohm with 5 V on the gate"), ("Legs", "Gate, drain, source")),
        ("Pick a logic level type. Others may need 10 V on the gate",),
        ("Warns above 20 V on the gate and above 30 A",), "Infineon"),
    'TMP36': Sheet(
        "Analog Devices TMP36GT9Z, TO-92",
        (("Volts", "2.7 to 5.5 V"), ("Draws", "Less than 0.05 mA"), ("At 25 °C", "Gives 0.75 V"), ("Each °C", "0.01 V more"),
         ("Range", "-40 to 125 °C"), ("Off by", "3 °C at most")),
        (), (), "Analog Devices"),
    'LDR': Sheet(
        "GL5528, a light-dependent resistor",
        (("Stands", "150 V and 100 mW"), ("Sees best", "540 nm, green"), ("Works from", "-30 to 70 °C")),
        ("On a small board with a 10k ohm resistor it gives volts instead of ohms",),
        ("Counts on 15k ohm at 10 lux. Real ones spread widely",), "GL55 series"),
    'SHARP': Sheet(
        "Sharp GP2Y0A21YK0F, infrared",
        (("Volts", "4.5 to 5.5 V"), ("Draws", "30 mA, 40 mA at most"), ("Range", "10 to 80 cm, 4 to 31 in"),
         ("At 80 cm", "Gives 0.4 V"), ("Size", "29.5 x 13 x 13.5 mm")),
        (), ("Closer than 4 in stays at the highest volts. The real one falls again there",), "Sharp"),
    'PIR': Sheet(
        "HC-SR501",
        (("Volts", "5 to 20 V"), ("Draws", "0.065 mA"), ("Gives", "3.3 V while it sees motion"), ("Sees", "3 to 7 m, about 110°"),
         ("Stays on", "About 3 s to 5 min, with a knob"), ("Size", "32 x 24 mm")),
        ("Many makers build it, and the numbers differ a little",),
        ("Works from 4.5 V and goes off at once",), "module guides, there is no single maker"),
    'SOIL': Sheet(
        "DFRobot SEN0193, capacitive",
        (("Volts", "3.3 to 5.5 V"), ("Draws", "5 mA"), ("Gives", "0 to 3.0 V, less when wetter"), ("Plug", "PH2.0, 3 pins"),
         ("Size", "98 x 23 mm")),
        (), ("Goes from 2.8 V when dry to 1.2 V when wet. Measure your own in air and in water",), "DFRobot"),
    'BENCHSUPPLY': Sheet(
        "Any adjustable lab supply",
        (("Look for", "0 to 30 V and a knob for the highest current"),),
        (), ("Up to 1 A, which you can change in its settings",), ""),
    'BLOCK9V': Sheet(
        "Energizer 522, alkaline",
        (("Volts", "9 V"), ("Size name", "6LR61, 1604A or PP3"), ("Size", "48.5 x 26.5 mm wide"), ("Weight", "46 g"), ("Top", "Two snaps")),
        (), ("Holds 4.5 Wh, about 500 mAh, behind 1.7 ohm",), "Energizer"),
    'FOURAA': Sheet(
        "Four Energizer E91, alkaline",
        (("Volts", "4 x 1.5 V make 6 V"), ("Size name", "AA, LR6 or 15A"), ("Resistance", "0.15 to 0.3 ohm each when fresh"),
         ("Each cell", "14.5 x 50.5 mm")),
        (), ("Holds 15 Wh behind 0.6 ohm",), "Energizer"),
    'LIPO': Sheet(
        "Adafruit 2011, 2,000 mAh",
        (("Volts", "3.7 V, 4.2 V when full"), ("Empty at", "3.0 V"), ("Charge with", "0.4 A, 2 A at most"), ("Gives", "2 A at most")),
        (), ("Holds 7.4 Wh and starts at 80%",), "Adafruit"),
}

ORDER_NUMBERS = {'UNO': "Arduino A000066", 'NANO': "Arduino A000005", 'MEGA': "Arduino A000067", 'ESP32C': "Espressif ESP32-DevKitC V4"}


def _board(key):
    b = boards.BOARDS[key]
    free = [p for p in b.pins if p.gpio is not None]
    rows = [("Chip", b.chip), ("Pins work at", f"{b.logic:g} V"),
            ("Each pin", f"{b.usual * 1000:.0f} mA" + (f", {b.most * 1000:.0f} mA at the very most" if b.most > b.usual else "")),
            ("Usable pins", f"{len({p.gpio for p in free})}, of which {len({p.gpio for p in free if 'A' in p.caps})} measure volts"),
            ("USB", f"5 V, {b.usb_amps * 1000:.0f} mA"), ("Draws by itself", f"About {b.draw * 1000:.0f} mA")]
    if b.vin:
        rows.insert(2, ("Battery on VIN", f"{b.vin[0]:g} to {b.vin[1]:g} V"))
    return Sheet(ORDER_NUMBERS.get(key, b.label), tuple(rows), () if key in ORDER_NUMBERS else ("Many makers build it, so compare the print on yours",),
                 ("What it draws by itself and what its 3.3 V pin can give are estimates",),
                 "Arduino" if b.logic == 5 else "Espressif" if key == 'ESP32C' else "guides in the README")


SHEETS.update({key: _board(key) for key in boards.BOARDS})
