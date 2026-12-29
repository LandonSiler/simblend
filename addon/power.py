# SPDX-License-Identifier: GPL-3.0-or-later
"""Direct or alternating current: which kind every side of every electric part carries.

Works on names and sides only, so the calculation (which knows the meshes) and the node
editor (which knows the wires) get the same answer.
"""

BOTH = {'SWITCH', 'RESISTOR', 'CAPACITOR', 'INDUCTOR', 'LED', 'FUSE', 'RELAY', 'PWM', 'POTENTIOMETER', 'TRANSISTOR'}  # same kind on both sides
RECTIFYING = {'DIODE', 'RECTIFIER'}
POLAR = {'ELECTROLYTIC', 'SUPER'}       # capacitors that alternating current destroys
IN, OUT, COIL = 0, 1, 2
SIDES = {'IN': IN, 'OUT': OUT, 'COIL': COIL}


def makes(role, s):
    """{side: kind} that a source sets."""
    if role == 'GENERATOR':
        return {IN: s.power_type}
    return {'BATTERY': {IN: 'DC'}, 'SOLAR': {IN: 'DC'}, 'CONVERTER': {OUT: 'DC'},
            'INVERTER': {OUT: 'AC'}, 'SENSOR': {OUT: 'DC'}}.get(role, {})


def needs(role, s):
    """{side: kind} that a part must get to work."""
    if role in {'BATTERY', 'SOLAR', 'GENERATOR'}:
        return makes(role, s)
    if role == 'LOAD':
        return {} if s.runs_on == 'ANY' else {IN: s.runs_on}
    if role == 'MOTOR':
        return {IN: s.motor_type}
    if role == 'CAPACITOR':
        return {IN: 'DC', OUT: 'DC'} if s.capacitor_type in POLAR else {}
    return {'LED': {IN: 'DC', OUT: 'DC'}, 'SENSOR': {IN: 'DC', OUT: 'DC'}, 'BUZZER': {IN: 'DC'}, 'CELL': {IN: 'DC', OUT: 'DC'},
            'TRANSISTOR': {IN: 'DC', OUT: 'DC'}, 'CONVERTER': {IN: 'DC', OUT: 'DC'},
            'PWM': {IN: 'DC', OUT: 'DC'}, 'INVERTER': {IN: 'DC', OUT: 'AC'}, 'DIODE': {OUT: 'DC'},
            'RECTIFIER': {OUT: 'DC'}}.get(role, {})


class Kinds:
    """parts: {name: (role, settings)}, joints: [(name, side, name, side)]."""

    def __init__(self, parts, joints):
        self._up = {}
        self.parts, self.notes, self.off = parts, [], set()
        self.splits = set()         # parts that turn AC into DC here
        for a, i, b, j in joints:
            self._join((a, i), (b, j))
        for name, (role, _s) in parts.items():
            if role in BOTH:
                self._join((name, IN), (name, OUT))
        self._found, self._hertz = {}, {}
        for name, (role, s) in parts.items():
            for side, kind in makes(role, s).items():
                self._mark((name, side), kind, s.hertz if kind == 'AC' else 0.0, name)
        left = [n for n, (role, _s) in parts.items() if role in RECTIFYING]
        for name in left:       # alternating current never gets past one of these
            if self.kind(name) == 'AC':
                self.splits.add(name)
        for name in left:
            if name in self.splits:
                self._mark((name, OUT), 'DC', 0.0, name)
        for name in left:
            if name not in self.splits and self.kind(name, OUT) != 'AC':
                self._join((name, IN), (name, OUT))
        for name, (role, s) in parts.items():
            for side, want in needs(role, s).items():
                kind = self.kind(name, side)
                if kind and kind != want:
                    self.off.add(name)
                    self.notes.append((name, self._advice(role, want, side)))
                    break

    @staticmethod
    def _advice(role, want, side):
        if role in {'GENERATOR', 'BATTERY', 'SOLAR'} or side == OUT and role != 'CAPACITOR':
            other = 'AC' if want == 'DC' else 'DC'
            return (f"gives {want} but is wired to {other}, so it stays off. "
                    + ("Join them with a rectifier or an inverter" if want == 'DC' else
                       "Join them with a rectifier"))
        if want == 'DC':
            hint = " or choose the Film type" if role == 'CAPACITOR' else ""
            return f"needs DC but gets AC, so it stays off. Put a rectifier before it{hint}"
        return "needs AC but gets DC, so it stays off. Put an inverter before it"

    def _root(self, key):
        self._up.setdefault(key, key)
        while self._up[key] != key:
            self._up[key] = key = self._up[self._up[key]]
        return key

    def _join(self, a, b):
        a, b = self._root(a), self._root(b)
        if a == b:
            return
        self._up[b] = a
        if hasattr(self, '_found') and b in self._found:
            self._mark(a, self._found[b], self._hertz[b], None)

    def _mark(self, key, kind, hertz, name):
        root = self._root(key)
        if kind == 'AC' and self._found.get(root) == 'AC' and name \
                and abs(self._hertz[root] - hertz) > 1e-6:
            self.notes.append((name, f"runs at {hertz:g} Hz on a {self._hertz[root]:g} Hz network. "
                                     "The numbers use one frequency"))
        if self._found.get(root) != 'AC':       # AC wins, and the DC parts are told about it
            self._found[root], self._hertz[root] = kind, hertz

    def kind(self, name, side=IN):
        """'AC', 'DC' or None when no source reaches this side."""
        return self._found.get(self._root((name, side)))

    def hertz(self, name, side=IN):
        return self._hertz.get(self._root((name, side)), 0.0)

    def group(self, name, side=IN):
        return self._root((name, side))
