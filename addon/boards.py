# SPDX-License-Identifier: GPL-3.0-or-later
"""The development boards that people use most: where their pins are, and what those stand.

Places count in steps of 2.54 mm, with the USB plug on the left. README.md lists the sources.
"""
from collections import namedtuple

# caps: 'D' digital, 'I' input only, 'A' measures volts, 'P' can do PWM, 'U' has a pull-up, 'S' starts the board,
# so it is better left alone, 'F' is taken by the memory chip
Pin = namedtuple('Pin', "label x y gpio caps rail")
Board = namedtuple('Board', "label text chip logic rail plugs wide tall pins usb_amps draw vin regulator3 usual most "
                            "total hot led flip pwm")
RAILS = {'5V': 'V5', '3V3': 'V3', '3V': 'V3', 'GND': 'GND', 'G': 'GND', 'VIN': 'VIN'}
OTHER = {'NC', 'RES', 'RST', 'EN', 'REF', 'IOREF', 'AREF', 'RSV', 'CMD', 'CLK', 'SD0', 'SD1', 'SD2', 'SD3', 'SCL', 'SDA'}


def _row(labels, x, y, facts, vin='VIN'):
    """Pins next to each other. facts: {label: (gpio, caps)}. An empty label leaves a gap."""
    out = []
    for k, label in enumerate(labels.split()):
        if label == '-':
            continue
        name, rail = label.partition('.')[0], RAILS.get(label.partition('.')[0])
        gpio, caps = facts.get(name, (None, ''))
        if rail == 'VIN':
            rail = vin
        out.append(Pin(name, x + k, y, gpio, caps, rail))
    return out


def _named(pins):
    """Give pins that share a label, such as GND, names of their own."""
    seen, out = {}, []
    for pin in pins:
        n = seen[pin.label] = seen.get(pin.label, 0) + 1
        out.append(pin if n == 1 else pin._replace(label=f"{pin.label}.{n}"))
    return tuple(out)


def _avr(pwm, analog, top):
    facts = {str(n): (n, 'DU' + ('P' if n in pwm else '') + ('S' if n < 2 else '')) for n in range(top)}
    facts.update({f"D{n}": (n, facts[str(n)][1]) for n in range(top)})
    facts.update({'RX0': (0, 'DUS'), 'TX1': (1, 'DUS')})
    for n in range(analog):
        facts[f"A{n}"] = (top + n, 'DUA')
    return facts


def _esp(rows):
    """rows: {caps: numbers}. Labels can be the number itself, D or IO with the number, or a name."""
    out = {}
    for caps, numbers in rows.items():
        for n in numbers:
            for label in (str(n), f"D{n}", f"IO{n}"):
                out[label] = (n, caps)
    return out


_uno = _avr({3, 5, 6, 9, 10, 11}, 6, 14)
_nano = {**_avr({3, 5, 6, 9, 10, 11}, 6, 14), 'A6': (20, 'IA'), 'A7': (21, 'IA')}
_mega = _avr({*range(2, 14), 44, 45, 46}, 16, 54)
_esp32 = _esp({'IA': (34, 35, 36, 39), 'DUPA': (4, 13, 14, 25, 26, 27, 32, 33), 'DUP': (16, 17, 18, 19, 21, 22, 23),
               'DUPAS': (0, 2, 12, 15), 'DUPS': (5,)})
_esp32.update({'VP': (36, 'IA'), 'VN': (39, 'IA'), 'RX0': (3, 'DUPS'), 'TX0': (1, 'DUPS'), 'RX': (3, 'DUPS'),
               'TX': (1, 'DUPS'), 'RX2': (16, 'DUP'), 'TX2': (17, 'DUP')})
_flash = {label: (None, 'F') for label in ("D0", "D1", "D2", "D3", "SD0", "SD1", "SD2", "SD3", "CMD", "CLK")}
_devkitc = {**_esp32, **_flash}       # Espressif prints D0 to D3 on the pins of the memory chip
_esp8266 = {'A0': (17, 'IA'), 'D0': (16, 'DP'), 'D1': (5, 'DUP'), 'D2': (4, 'DUP'), 'D3': (0, 'DUPS'), 'D4': (2, 'DUPS'),
            **{label: fact for label, fact in _flash.items() if label not in {"D0", "D1", "D2", "D3"}},
            'D5': (14, 'DUP'), 'D6': (12, 'DUP'), 'D7': (13, 'DUP'), 'D8': (15, 'DPS'), 'RX': (3, 'DUPS'), 'TX': (1, 'DUPS')}
_c3 = _esp({'DUPA': (0, 1, 3, 4, 5), 'DUPAS': (2,), 'DUP': (6, 7, 10, 20, 21), 'DUPS': (8, 9)})

BOARDS = {
    'UNO': Board(
        "Arduino Uno R3", "The board that most lessons use. 5 V pins", "ATmega328P", 5.0, 'V5', False, 28, 21,
        _named(_row("SCL SDA AREF GND 13 12 11 10 9 8 - 7 6 5 4 3 2 1 0", 8, 20, _uno)
               + _row("NC IOREF RES 3V3 5V GND GND VIN - A0 A1 A2 A3 A4 A5", 12, 1, _uno)),
        0.5, 0.045, (7.0, 12.0, 20.0), 0.05, 0.020, 0.040, 0.200, 5.5, '13', False, 490),
    'NANO': Board(
        "Arduino Nano", "A Uno that fits on the breadboard. 5 V pins", "ATmega328P", 5.0, 'V5', True, 17, 7,
        _named(_row("D12 D11 D10 D9 D8 D7 D6 D5 D4 D3 D2 GND RST RX0 TX1", 1, 6, _nano)
               + _row("D13 3V3 AREF A0 A1 A2 A3 A4 A5 A6 A7 5V RST GND VIN", 1, 0, _nano)),
        0.5, 0.020, (7.0, 12.0, 20.0), 0.05, 0.020, 0.040, 0.200, 5.5, 'D13', False, 490),
    'MEGA': Board(
        "Arduino Mega 2560", "Many more pins than a Uno, Rev3. 5 V pins", "ATmega2560", 5.0, 'V5', False, 41, 21,
        _named(_row("SCL SDA AREF GND 13 12 11 10 9 8 - 7 6 5 4 3 2 1 0 - 14 15 16 17 18 19 20 21", 8, 20, _mega)
               + _row("NC IOREF RES 3V3 5V GND GND VIN - A0 A1 A2 A3 A4 A5 A6 A7 - A8 A9 A10 A11 A12 A13 A14 A15", 10, 1, _mega)
               + [Pin(label, 38 + k % 2, 18 - k // 2, *(_mega.get(label, (None, ''))), RAILS.get(label))
                  for k, label in enumerate(["5V", "5V", *map(str, range(22, 54)), "GND", "GND"])]),
        0.5, 0.060, (7.0, 12.0, 20.0), 0.05, 0.020, 0.040, 0.200, 5.5, '13', False, 490),
    'ESP32': Board(
        "ESP32 DevKit V1", "Wi-Fi and Bluetooth, 30 pins. 3.3 V pins", "ESP32", 3.3, 'V3', True, 20, 10,
        _named(_row("VIN GND D13 D12 D14 D27 D26 D25 D33 D32 D35 D34 VN VP EN", 1, 9, _esp32, 'V5')
               + _row("3V3 GND D15 D2 D4 RX2 TX2 D5 D18 D19 D21 RX0 TX0 D22 D23", 1, 0, _esp32, 'V5')),
        0.5, 0.080, None, 0.6, 0.020, 0.040, 1.2, 3.6, 'D2', False, 5000),
    'ESP32C': Board(
        "ESP32 DevKitC V4", "Espressif's own board with 38 pins, WROOM module. 3.3 V pins", "ESP32", 3.3, 'V3', True, 22, 10,
        _named(_row("5V CMD D3 D2 IO13 GND IO12 IO14 IO27 IO26 IO25 IO33 IO32 IO35 IO34 VN VP EN 3V3", 1, 9, _devkitc)
               + _row("CLK D0 D1 IO15 IO2 IO0 IO4 IO16 IO17 IO5 IO18 IO19 GND IO21 RX TX IO22 IO23 GND", 1, 0, _devkitc)),
        0.5, 0.080, None, 0.6, 0.020, 0.040, 1.2, 3.6, None, False, 5000),
    'NODEMCU': Board(
        "NodeMCU ESP8266", "The first cheap Wi-Fi board. 3.3 V pins", "ESP8266", 3.3, 'V3', True, 19, 10,
        _named(_row("VIN GND RST EN 3V3 GND CLK SD0 CMD SD1 SD2 SD3 RSV RSV A0", 1, 9, _esp8266, 'V5')
               + _row("3V3 GND TX RX D8 D7 D6 D5 GND 3V3 D4 D3 D2 D1 D0", 1, 0, _esp8266, 'V5')),
        0.5, 0.075, None, 0.6, 0.012, 0.012, 0.2, 3.6, 'D4', True, 1000),
    'D1MINI': Board(
        "Wemos D1 Mini", "A small ESP8266 with Wi-Fi, V3 and V4. 3.3 V pins", "ESP8266", 3.3, 'V3', True, 12, 10,
        _named(_row("3V3 D8 D7 D6 D5 D0 A0 RST", 1, 9, _esp8266)
               + _row("5V GND D4 D3 D2 D1 RX TX", 1, 0, _esp8266)),
        0.5, 0.075, None, 0.5, 0.012, 0.012, 0.2, 3.6, 'D4', True, 1000),
    'C3MINI': Board(
        "ESP32-C3 SuperMini", "The smallest one, with Wi-Fi. Clones differ, so check yours. 3.3 V pins", "ESP32-C3", 3.3, 'V3', True, 10, 7,
        _named(_row("5V GND 3V3 4 3 2 1 0", 1, 6, _c3)
               + _row("5 6 7 8 9 10 20 21", 1, 0, _c3)),
        0.5, 0.040, None, 0.5, 0.020, 0.040, 0.5, 3.6, '8', True, 5000),
}
ITEMS = [(key, b.label, b.text) for key, b in BOARDS.items()]


def pin_of(board, label):
    return next((p for p in BOARDS[board].pins if p.label == label), None)


def find(board, name):
    """The number of a pin by any usual name, such as 13, D13 or GPIO13, or None."""
    pins, want = BOARDS[board].pins, str(name).strip().upper()
    for k, p in enumerate(pins):
        if p.label.upper() == want:
            return k
    number = want.removeprefix("GPIO").removeprefix("IO").removeprefix("D")
    if number.isdigit():
        return next((k for k, p in enumerate(pins) if p.gpio == int(number)), None)
    return None


def can(pin, cap):
    return pin is not None and cap in pin.caps


def usable(pin):
    """Whether a pin is one that a program can use."""
    return pin.gpio is not None
