# SPDX-License-Identifier: GPL-3.0-or-later
"""Two pages of the Chemistry tab: the ring of elements that a chemical is made of, and the atom viewer."""
import math

from . import bonds, elements, holo, matter
from .guide import CYAN, INK, SOFT, WARM, WHITE, _mix, _smooth

ROOT3 = holo.ROOT3
CORNERS = {1: (0,), 2: (4, 1), 3: (0, 2, 4), 4: (5, 1, 2, 4), 5: (0, 1, 2, 4, 5), 6: (0, 1, 2, 3, 4, 5)}      # of a ring, clockwise from its top
BONDS = {'ION': (0.95, 0.45, 0.42), 'HALF': (0.90, 0.60, 0.20), 'SHARE': (0.20, 0.62, 0.95), 'METAL': (0.50, 0.55, 0.66), 'NONE': (0.55, 0.45, 0.95)}
atom = {'of': None, 'with': None, 'since': 0.0}     # the element of the atom viewer, the partner that was clicked, and when


def ring(key):
    """[(corner, element, how many atoms)] of a chemical: each atom on its own while six corners are enough, else one corner for each element."""
    parts = elements.inside(key)
    if not parts:
        return []
    if sum(n for _e, n in parts) <= 6:
        singles = [(e, 1) for e, n in parts for _k in range(int(n))]
        if len(parts) == 2 and len(singles) == 3:       # the odd one between the other two, as in water
            singles.sort(key=lambda p: dict((e.symbol, n) for e, n in parts)[p[0].symbol])
        parts = singles
    parts = parts[:6]
    return [(at, e, int(n)) for at, (e, n) in zip(CORNERS[len(parts)], parts)]


def corner(x, y, r, k):
    a = math.radians(90 - 60 * k)
    return x + r * math.cos(a), y + r * math.sin(a)


def held(key):
    """How the atoms of a chemical hold together: (kind of bond, a sentence)."""
    parts = [e for e, _n in elements.inside(key)]
    metals = [e for e in parts if bonds.metal(e)]
    others = [e for e in parts if not bonds.metal(e)]
    if not parts:
        return None
    if not others:
        return 'METAL', "Atoms of a metal, held by electrons that drift around all of them"
    if metals or 'NH4' in key:
        inner = len(others) > 1 or not metals
        return 'ION', "Ions that attract each other" + (". Inside of the larger ones, atoms share electrons" if inner else "")
    return 'SHARE', "Molecules, whose atoms share electrons" if key != 'SiO2' else "One large net of atoms that share electrons"


# ---- the ring of a chemical

def draw_ring(cv, under, mid, over, items, key, room, ui):
    """A chemical in the middle of the ring of its elements, and beside it where it belongs and what it does."""
    x0, y0, x1, y1 = room
    now, group = cv.now, cv.group_of(key)
    tone = CYAN if key == 'H2O' else cv.GROUP_TONES.get(group, CYAN)
    made, used = cv.around(key) if key != 'H2O' else ([(k, one) for k, (one, *sides) in enumerate(cv.links()) if key in sides[way]] for way in (1, 0))
    pretty, name = matter.pretty(key), cv.name_of(key)
    poured, title = key in cv.glass, name if name == pretty else f"{name}   {pretty}"
    buttons = [("Back", 'BACK', 'BACK', "", CYAN)] + ([("In the Glass" if poured else "Put in the Glass", 'CHECK' if poured else 'PLUS', 'POUR', key, cv.GREEN if poured else CYAN)] if key != 'H2O' else []) \
        + ([(f"Web of {len(made) + len(used)} Reactions" if len(made) + len(used) > 1 else "Its Reaction", 'LINKS', 'WEB', key, CYAN)] if (made or used) and key != 'H2O' else [])
    parts, sub = elements.inside(key), cv.sub_of(key)
    line = " + ".join(e.name for e, _n in parts[:6]) + ("   \u2192   " if parts else "") + dict(cv.GROUPS).get(group, "") + (f", {sub.lower()}" if sub else "") if key != 'H2O' else "Hydrogen + Oxygen"
    bar = cv._top(items, room, ui, title, line, buttons, tone)
    foot = cv._hint(items, x0, x1, y0, ui, "The ring shows what it is made of, not its true shape. Click an element to look into its atom" if parts else "Click a reaction to see how it works")
    low, wide = y0 + foot, x1 - x0
    left, right = x0 + 28 * ui, x1 - 28 * ui
    if wide > 760 * ui and bar - low > 200 * ui:
        cv._side(items, key, left, low + 8 * ui, left + 262 * ui, bar - 20 * ui, tone, ui, parts=False)
        left += 262 * ui + 20 * ui
    if wide > 1080 * ui and bar - low > 200 * ui:
        _belongs(cv, under, over, key, group, sub, made, used, right - 330 * ui, low + 8 * ui, right, bar - 20 * ui, tone, ui)
        right -= 330 * ui + 20 * ui
    cx, cy = (left + right) / 2, (low + bar) / 2 + 8 * ui
    r = min((right - left) / 5.6, (bar - low - 24 * ui) / 4.8, 118 * ui)
    clock, age, still = now['clock'], now['clock'] - now['opened'], cv._still()
    beat, come = None if still else clock, _smooth(age / 0.5)
    far, spots = 1.86 * r, ring(key)
    highs = [corner(0, 0, far, k)[1] + 0.6 * r for k, _e, _n in spots] + [far]
    lows = [corner(0, 0, far, k)[1] - 0.6 * r for k, _e, _n in spots] + [-far]
    cy = (low + bar) / 2 - (max(highs) + min(lows)) / 2 - (0 if bar - low > 260 * ui else 2 * ui)
    under.fade = over.fade = mid.fade = come
    if spots:
        # The ring, with a second line inside every other side as in drawings of benzene
        ends = [corner(cx, cy, far * (0.75 + 0.25 * come), k) for k in range(6)]
        for k in range(6):
            a, b = ends[k], ends[(k + 1) % 6]
            holo.beam(under, [a, b], tone, ui, 0.55, beat)
            if k % 2:
                inner = [(cx + (x - cx) * 0.87, cy + (y - cy) * 0.87) for x, y in (a, b)]
                p, q = ([m + (n - m) * t for m, n in zip(*inner)] for t in (0.14, 0.86))
                under.line([tuple(p), tuple(q)], (*tone, 0.5))
        taken = {k for k, _e, _n in spots}
        for k, (x, y) in enumerate(ends):
            if k not in taken:
                holo.glow_dot(under, x, y, 9 * ui, tone, 0.6)
                under.circle(x, y, 3 * ui, (*_mix(tone, WHITE, 0.2), 1), 12)
        for order, (k, e, n) in enumerate(spots):
            here = _smooth((age - 0.15 - 0.07 * order) / 0.4)
            x, y = ends[k]
            mid.fade = over.fade = here
            shade = elements.KINDS[e.kind][1]
            under.fade = here
            holo.beam(under, [(cx + (x - cx) * 0.52, cy + (y - cy) * 0.52), (cx + (x - cx) * 0.70, cy + (y - cy) * 0.70)], shade, ui, 0.4 + 0.6 * cv._lit(('ELEMENT', e.symbol)), beat, False)
            cv._hex(mid, over, 'ELEMENT', e.symbol, x, y, r * 0.60 * (0.5 + 0.5 * here), shade, ui, cv._lit(('ELEMENT', e.symbol)), count=n, action='ELEMENT')
        under.fade = mid.fade = over.fade = come
    holo.dial(under, cx, cy, r * 1.16, tone, 0.0 if still else clock, ui, 0.7)
    cv._hex(mid, over, 'CHEM', key, cx, cy, r * 0.92, tone, ui, 0.3)
    how = held(key)
    if how and bar - low > 260 * ui:
        shade, y = BONDS[how[0]], max(cy + min(lows) - 26 * ui, low + 6 * ui)
        text = over.fit(how[1], 11 * ui, right - left - 30 * ui)
        a = cx - over.wide(text, 11 * ui) / 2
        over.circle(a - 11 * ui, y + 4 * ui, 4 * ui, (*shade, 1), 14)
        over.text(a, y, text, 11 * ui, (*_mix(INK, SOFT, 0.35), 1))
    under.fade = mid.fade = over.fade = 1.0
    return x0, low, x1, bar


def _belongs(cv, under, over, key, group, sub, made, used, x0, y0, x1, y1, tone, ui):
    """The category of a chemical, and as many of its reactions as there is room for."""
    age = cv.now['clock'] - cv.now['opened']
    come = _smooth((age - 0.1) / 0.35)
    under.fade = over.fade = come
    x0, x1 = x0 + (1 - come) * 24 * ui, x1 + (1 - come) * 24 * ui
    high = y1
    if key != 'H2O':
        text = cv.GROUP_TEXT[group]
        lines = over.wrap(text, 11 * ui, x1 - x0 - 36 * ui)[:4 if y1 - y0 > 260 * ui else 0]
        tall, lit = 48 * ui + 16 * ui * len(lines), cv._lit(('GROUP', group))
        holo.panel(under, x0, high - tall, x1, high, tone, ui, lit, 12)
        holo.cell(under, x0 + 26 * ui, high - 24 * ui, 12 * ui, tone, lit, cv.now['clock'], 0.45, deep=False)
        end = over.text(x0 + 46 * ui, high - 28 * ui, dict(cv.GROUPS)[group], 13 * ui, (*INK, 1), True)
        if sub:
            over.text(end + 10 * ui, high - 27.5 * ui, over.fit(sub.upper(), 8.5 * ui, x1 - end - 40 * ui), 8.5 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=1 * ui)
        over.icon('NEXT', x1 - 26 * ui, high - 29 * ui, 10 * ui, (*_mix(tone, INK, 0.3), 0.6 + 0.4 * lit))
        for k, line in enumerate(lines):
            over.text(x0 + 18 * ui, high - 49 * ui - 16 * ui * k, line, 11 * ui, (*_mix(INK, SOFT, 0.35), 1))
        over.spot(x0, high - tall, x1, high, 'GROUP', group)
        high -= tall + 20 * ui
    rows = [("TAKES PART IN", used), ("MADE BY", made)]
    each, room = 58 * ui, high - y0
    fits = max(int((room - 22 * ui * sum(bool(r[1]) for r in rows)) / each), 0)
    for k, (title, all_) in enumerate(rows):
        if not all_ or fits < 1:
            continue
        others = 0 if k or not made else 1
        shown = all_[:max(fits - min(others * 2, len(made) if others else 0), 1)]
        fits -= len(shown)
        end = over.text(x0 + 4 * ui, high - 10 * ui, title, 9 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1.2 * ui)
        over.text(end + 10 * ui, high - 10 * ui, str(len(all_)), 9 * ui, (*SOFT, 1))
        high -= 20 * ui
        for number, *_rest in shown:
            cv._node(under, over, number, x0, high - each + 8 * ui, x1 - x0, each - 8 * ui, ui)
            high -= each
        high -= 6 * ui
    if not made and not used:
        over.text(x0 + 4 * ui, high - 12 * ui, over.fit("It only shows the pH, and reacts with nothing here" if key in matter.INDICATORS else "The library has no reaction with it", 11 * ui, x1 - x0), 11 * ui, (*SOFT, 1))
    under.fade = over.fade = 1.0


# ---- the atom viewer

def draw_atom(cv, under, mid, over, items, symbol, room, ui):
    """An atom with its rings of electrons. The outer one decides what it bonds with: at the left why, at the right with what."""
    x0, y0, x1, y1 = room
    e, now = elements.FIND[symbol], cv.now
    if atom['of'] != symbol:
        atom.update({'of': symbol, 'with': None, 'since': now['clock']})
    tone, count = elements.KINDS[e.kind][1], len(elements.holding(symbol))
    buttons = [("Back", 'BACK', 'BACK', "", CYAN), ("Periodic Table", 'TABLE', 'GROUP', 'TABLE', CYAN)]
    if count:
        buttons.append((f"{count} Chemical{'s' if count > 1 else ''} with It", 'LINKS', 'WEB', ('ELEMENT', symbol), CYAN))
    bar = cv._top(items, room, ui, f"{e.name}   {symbol}", f"Element {e.number}   {elements.KINDS[e.kind][0]}   {elements.weight(e)} g/mol", buttons, tone)
    foot = cv._hint(items, x0, x1, y0, ui, "Click a partner at the right to see how the two hold on to each other" if atom['with'] is None else "Click the partner again to see the atom alone")
    low, wide = y0 + foot, x1 - x0
    left, right, top, floor = x0 + 28 * ui, x1 - 28 * ui, bar - 18 * ui, low + 8 * ui
    s = min(max((top - floor) / (430 * ui), 0.8), 1.25) * ui
    big = wide > 860 * ui
    if big:
        side = min(290 * s, wide * 0.27)
        _reasons(cv, items, e, left, floor, left + side, top, tone, s)
        left += side + 14 * ui
    other = elements.FIND.get(atom['with'])
    if wide > 560 * ui:
        side = min(300 * s, wide * 0.30)
        _strongest(cv, items, e, right - side, floor, right, top, tone, s)
        right -= side + 14 * ui
    age = now['clock'] - atom['since']
    cx, cy = (left + right) / 2, (floor + top) / 2
    beat = 0.0 if cv._still() else now['clock']
    if other is None:
        r = min((right - left) * 0.44, (top - floor) * 0.43)
        cy += 6 * ui
        _alone(cv, under, over, e, cx, cy, r, tone, beat, ui, _smooth(age / 0.8))
    else:
        _pair(cv, under, over, e, other, left, floor, right, top, beat, age, ui)
    if other is None:
        for way in (-1, 1):         # its neighbors in the table, in the lower corners
            if 0 < e.number + way <= len(elements.TABLE):
                near = elements.TABLE[e.number + way - 1]
                shade, lit, q = elements.KINDS[near.kind][1], cv._lit(('ELEMENT', near.symbol)), 17 * s
                x, y = left + q + 22 * ui if way < 0 else right - q - 22 * ui, floor + q + 4 * ui
                cv._hex(mid, over, 'ELEMENT', near.symbol, x, y, q, shade, ui, lit, action='ELEMENT')
                if right - left > 300 * ui:
                    over.icon('BACK' if way < 0 else 'NEXT', x + way * (q + 10 * ui) - 5 * ui, y - 5 * ui, 10 * ui, (*_mix(shade, INK, 0.4), 0.6 + 0.4 * lit))
    return x0, low, x1, bar


def _atom(under, over, e, x, y, r, tone, beat, ui, come=1.0, hold=None, valence=True, extra=0, bright=1.0):
    """An atom. hold: how many electrons its outer ring shows, places that are empty are open circles. extra: electrons that came in from others."""
    counts = list(e.shells)
    n = len(counts)
    for k in range(7, 0, -1):
        under.circle(x, y, r * 0.045 * k * come, (*_mix(tone, WHITE, 0.35), 0.15), 24)
    for s, count in enumerate(counts):
        q = ring_at(r, n, s) * _smooth(come * 1.6 - s * 0.6 / n)
        last = s == n - 1
        if last:
            break
        holo.arc(under, x, y, q, 0, 360, (*tone, 0.28 * bright), 56)
        turn = beat * (22 - 2.4 * s) * (1 if s % 2 else -1)
        size = min(2.1 * ui, q * math.pi / count * 0.7)
        for k in range(count):
            a = math.radians(turn + 360 * k / count)
            over.circle(x + q * math.cos(a), y + q * math.sin(a), size, (*_mix(tone, WHITE, 0.3), come * bright), 8)
    q = r * _smooth(come * 1.6 - (n - 1) * 0.6 / n)
    if not valence:
        return q
    count = counts[-1] if hold is None else hold
    slots = max(bonds.places(e), count + extra) if bonds.main(e) or extra else max(count, 1)
    for wide, alpha in ((5.0, 0.10), (3.0, 0.14)):          # the outer ring glows
        for off in (-wide, wide):
            holo.arc(under, x, y, max(q + off * ui * 0.5, 1), 0, 360, (*tone, alpha * bright * 2), 64)
    holo.arc(under, x, y, q, 0, 360, (*tone, 0.95 * bright), 64)
    for k, a in enumerate(places_of(slots)):
        px, py = x + q * math.cos(a), y + q * math.sin(a)
        if k < count:
            holo.glow_dot(under, px, py, 12 * ui, tone, 0.5 * bright)
            over.circle(px, py, 5 * ui, (*_mix(tone, INK, 0.12), come * bright), 16)
            over.circle(px - 1.4 * ui, py + 1.6 * ui, 1.6 * ui, (1, 1, 1, 0.8 * come * bright), 8)
        elif k < count + extra:
            holo.glow_dot(under, px, py, 13 * ui, WARM, 0.6)
            over.circle(px, py, 5 * ui, (*WARM, come), 16)
        else:
            over.circle(px, py, 5.4 * ui, (*_mix(WHITE, tone, 0.75), come * max(bright, 0.8)), 18)
            over.circle(px, py, 3.7 * ui, (1, 1, 1, come * max(bright, 0.8)), 16)
    return q


def ring_at(r, n, s):
    return r * (0.34 + 0.66 * (s + 1) / n)


def places_of(slots):
    """Angles for the electrons of the outer ring, in pairs as schoolbooks draw them, single ones first."""
    if slots == 8:
        return [math.radians(a) for a in (90, 0, 270, 180, 106, 16, 286, 196)]
    if slots == 2:
        return [math.pi / 2, -math.pi / 2]
    return [2 * math.pi * k / slots for k in range(slots)]


def _alone(cv, under, over, e, cx, cy, r, tone, beat, ui, come):
    holo.dial(under, cx, cy, r * 1.09, tone, beat, ui, 0.55)
    _atom(under, over, e, cx, cy, r, tone, beat, ui * min(max(r / (150 * ui), 0.75), 1.5), come)
    size = r * 0.20
    over.text(cx - over.wide(e.symbol, size, 0, True) / 2, cy - size * 0.34, e.symbol, size, (*INK, 1), True)
    text, small = "VALENCE RING", min(max(r * 0.055, 8 * ui), 12 * ui)
    y = cy - r - 4 * ui - small * 1.5
    a = cx - over.wide(text, small, 0, True) / 2 - 4 * ui
    over.box(a - 8 * ui, y - 5 * ui, cx + (cx - a) + 8 * ui, y + small + 3 * ui, (1, 1, 1, 0.88), 7 * ui, (*tone, 0.6))
    over.text(a, y, text, small, (*_mix(tone, INK, 0.45), 1), True, apart=0.6 * ui)


def _pair(cv, under, over, a, b, x0, y0, x1, y1, beat, age, ui):
    """Two atoms and what their outer electrons do. Runs through again and again, or shows the end while all is still."""
    how = bonds.kind(a, b)
    if how in {'ION', 'HALF'} and bonds.metal(b) and not bonds.metal(a):
        a, b = b, a             # what gives stands at the left
    still = cv._still()
    t = 1.0 if still else min((age % 7.0) / 3.2, 1.0) if how != 'METAL' else 1.0
    s = min(max((y1 - y0) / (330 * ui), 0.75), 1.4) * ui
    caption = 46 * s
    r = min((x1 - x0) / 4.7, (y1 - y0 - caption - 24 * s) / 2.2)
    cy = y0 + caption + (y1 - y0 - caption) / 2
    colors = [elements.KINDS[e.kind][1] for e in (a, b)]
    if colors[0] == colors[1]:
        colors[1] = _mix(colors[1], (0.55, 0.40, 0.95), 0.45)
    na, nb = bonds.outer(a), bonds.outer(b)
    apart = {'ION': 2.45 - 0.25 * _smooth(t * 2 - 1.0), 'HALF': 2.5 - 0.72 * _smooth(t), 'SHARE': 2.5 - 0.72 * _smooth(t), 'METAL': 1.9, 'NONE': 2.5}[how]
    ax, bx = (x0 + x1) / 2 - apart * r / 2, (x0 + x1) / 2 + apart * r / 2
    dot = s * min(max(r / (110 * ui), 0.6), 1.2)
    if how == 'ION':
        gives, takes = min(bonds.needs(a), na) if bonds.main(a) else max(na, 1), max(bonds.missing(b), 0)
        moves = min(gives, takes)
        gone = _smooth(t * 1.7 - 0.25)
        _atom(under, over, a, ax, cy, r, colors[0], beat, dot, hold=na if gone <= 0 else na - moves, bright=1.0 if gone <= 0 else 1 - 0.45 * gone)
        _atom(under, over, b, bx, cy, r, colors[1], beat, dot, extra=moves if gone >= 1 else 0)
        if 0 < gone < 1:
            slots = [(bx + r * math.cos(p), cy + r * math.sin(p)) for p in places_of(8 if bonds.places(b) == 8 else 2)][nb:nb + moves]
            starts = [(ax + r * math.cos(p), cy + r * math.sin(p)) for p in places_of(bonds.places(a) if bonds.main(a) else max(na, 1))][max(na - moves, 0):na]
            for (px, py), (qx, qy) in zip(starts, slots):
                x, y = px + (qx - px) * gone, py + (qy - py) * gone + math.sin(math.pi * gone) * r * 0.45
                holo.glow_dot(under, x, y, 16 * dot, WARM, 0.8)
                over.circle(x, y, 5.5 * dot, (*WARM, 1), 16)
        if gone >= 1:
            holo.beam(under, [(ax + r * 1.03, cy), (bx - r * 1.03, cy)], WARM, ui, 0.9, None if still else beat)
        labels = (bonds.ion(a, moves), bonds.ion(b, -moves)) if gone >= 1 else (a.symbol, b.symbol)
    elif how in {'SHARE', 'HALF'}:
        pairs = 3 if {a.symbol, b.symbol} in ({'N'}, {'C', 'O'}, {'C', 'N'}, {'N', 'P'}) else 1 if how == 'HALF' else max(min(bonds.missing(a), bonds.missing(b), na, nb, 3), 1)
        if a.symbol == b.symbol and a.symbol in {'C', 'Si', 'Ge', 'B'}:
            pairs = 2
        near = _smooth(t * 1.6 - 0.6)
        for e, x, color, n, way in ((a, ax, colors[0], na, 0.0), (b, bx, colors[1], nb, math.pi)):
            q = _atom(under, over, e, x, cy, r, color, beat, dot, valence=False)
            holo.arc(under, x, cy, q, 0, 360, (*color, 0.95), 64)
            holo.arc(under, x, cy, q + 3 * ui, 0, 360, (*color, 0.25), 64)
            rest = 2 if {a.symbol, b.symbol} == {'C', 'O'} else max(n - pairs, 0)       # there, oxygen brings a whole pair
            for k in range(rest):          # the ones that take no part stay on the far side
                p = way + math.pi + (k - (rest - 1) / 2) * min(0.42, 2.9 / max(rest, 1))
                over.circle(x + q * math.cos(p), cy + q * math.sin(p), 5 * dot, (*_mix(color, INK, 0.12), 1), 16)
        lean = 0.0 if a.pull is None or b.pull is None else min(max((b.pull - a.pull) * 0.09, -0.16), 0.16) * r
        for k in range(pairs):
            y = cy + (k - (pairs - 1) / 2) * min(0.30 * r, 24 * dot)
            for x, color, side in ((ax + r, colors[0], -1), (bx - r, colors[1], 1)):
                goal = (ax + bx) / 2 + side * 7 * dot + lean
                px = x + (goal - x) * near
                holo.glow_dot(under, px, y, (12 + 5 * near) * dot, _mix(color, WARM, 0.6 * near), 0.75)
                over.circle(px, y, 5 * dot, (*_mix(_mix(color, INK, 0.12), WARM, 0.8 * near), 1), 16)
        labels = a.symbol, b.symbol
    elif how == 'METAL':
        for e, x, color in ((a, ax, colors[0]), (b, bx, colors[1])):
            _atom(under, over, e, x, cy, r, color, beat, dot, valence=False)
            holo.arc(under, x, cy, r, 0, 360, (*color, 0.35), 64)
        total = min(na + nb, 10)
        wide, high = (bx - ax) / 2 + r * 0.85, r * 0.78
        for k in range(total):          # they drift around both
            p = 2 * math.pi * k / total + beat * 0.5
            x, y = (ax + bx) / 2 + wide * math.cos(p), cy + high * math.sin(p) * (1.0 + 0.1 * math.sin(3 * p + k))
            holo.glow_dot(under, x, y, 14 * dot, WARM, 0.6)
            over.circle(x, y, 5 * dot, (*WARM, 1), 16)
        labels = a.symbol, b.symbol
    else:
        for e, x, color in ((a, ax, colors[0]), (b, bx, colors[1])):
            _atom(under, over, e, x, cy, r, color, beat, dot)
        labels = a.symbol, b.symbol
    size = r * 0.24
    for text, x in zip(labels, (ax, bx)):
        over.text(x - over.wide(text, size, 0, True) / 2, cy - size * 0.34, text, size, (*INK, 1), True)
    # What it is called, and what it usually makes
    both = ''.join(sorted((a.symbol, b.symbol)))
    made, tone = 'CO' if both == 'CO' else bonds.formula(a, b), BONDS[how]
    title = {'ION': f"{a.name} gives, {b.name.lower()} takes", 'HALF': f"{b.name} pulls the shared pair closer", 'METAL': "Electrons drift around both", 'NONE': "Full rings, nothing to share"}.get(how) \
        or (f"{bonds.WORDS[pairs].capitalize()} shared pairs" if pairs > 1 else "One shared pair")
    title += f"   {made}" if made else ""
    size = 14 * s
    size = min(size, size * (x1 - x0 - 20 * ui) / max(over.wide(title, size, 0, True), 1))
    y = max(cy - r - 40 * s, y0 + 22 * s)
    over.text((x0 + x1) / 2 - over.wide(title, size, 0, True) / 2, y, title, size, (*INK, 1), True)
    more = "Two atoms alone" + (f". {made} needs more than one of a kind to come out even" if made and any(c in "₂₃₄₅" for c in made) and a.symbol != b.symbol else "")
    line = over.fit(ALSO.get(both, more), 10.5 * s, x1 - x0 - 10 * ui)
    over.text((x0 + x1) / 2 - over.wide(line, 10.5 * s) / 2, y - 18 * s, line, 10.5 * s, (*_mix(tone, INK, 0.45), 1))


ALSO = {'CO': "Carbon monoxide. In CO₂, carbon shares two pairs with each oxygen", 'OSi': "In sand, each silicon shares one pair with each of four oxygens",
        'CC': "In diamond, each atom shares one pair with each of four others", 'SiSi': "In a crystal, each atom shares one pair with each of four others"}


def _reasons(cv, pen, e, x0, y0, x1, y1, tone, ui):
    """The pane that explains the outer ring."""
    room, size, step = x1 - x0 - 38 * ui, 11.5 * ui, 16.5 * ui
    age = cv.now['clock'] - cv.now['opened']
    rows = [("THE VALENCE RING", bonds.ring(e)), ("SO WHAT DOES IT DO", bonds.why(e))]
    lines = [(title, pen.wrap(text, size, room)) for title, text in rows]
    first = bonds.STATES.get(e.symbol, (None,))[0]
    facts = [("Rings, from the inside", "  ".join(map(str, e.shells)))] + ([("Pull on electrons, 0.8 to 4", f"{e.pull:g}")] if e.pull is not None else []) \
        + ([("To take one electron away", f"{first:,} kJ/mol")] if first else [])
    needs = 36 * ui + sum(26 * ui + step * len(l) for _t, l in lines) + 34 * ui * len(facts)
    y0 = max(y0, y1 - needs)
    pen.fade = _smooth(age / 0.35)
    pen.spot(x0, y0, x1, y1, 'PANE')
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.0, 14, sweep=age / 0.9 if age < 0.9 else None)
    holo.scale(pen, x0 + 22 * ui, y1 - 4 * ui, x1 - 70 * ui, tone, ui, 0.35)
    left, y = x0 + 20 * ui, y1 - 12 * ui
    for title, wrapped in lines:
        y -= 18 * ui
        if y < y0 + 10 * ui:
            break
        pen.text(left, y, title, 9 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1.2 * ui)
        y -= 2 * ui
        for line in wrapped:
            if y - step < y0 + 10 * ui:
                break
            y -= step
            pen.text(left, y, line, size, (*_mix(INK, SOFT, 0.25), 1))
        y -= 6 * ui
    for label, value in facts:
        if y - 34 * ui < y0 + 6 * ui:
            break
        y -= 34 * ui
        holo.readout(pen, left, y, label, value, tone, ui, 12, room)
    pen.fade = 1.0


def _strongest(cv, pen, e, x0, y0, x1, y1, tone, ui):
    """What it bonds with most strongly, as bars. A click shows the bond."""
    rows = bonds.partners(e.symbol)
    age = cv.now['clock'] - cv.now['opened']
    pen.fade = _smooth((age - 0.1) / 0.35)
    room, chosen = x1 - x0 - 38 * ui, atom['with']
    text = bonds.reason(e, elements.FIND[chosen]) if chosen else None
    if not rows:
        text = "Nobody has measured how strongly it bonds." + (f" It should act much like {elements.TABLE[e.number - 33].name.lower()} above it in the table." if e.symbol in {'Fr', 'At', 'Rn'} else "")
    elif text is None:
        text = bonds.reason(e, elements.FIND[rows[0][0]])
    lines = pen.wrap(text, 11 * ui, room)
    gap = min(max((y1 - y0 - 66 * ui - 16 * ui * len(lines)) / max(len(rows), 1), 26 * ui), 40 * ui)
    needs = 64 * ui + gap * len(rows) + 16 * ui * len(lines) + 14 * ui
    y0 = max(y0, y1 - needs)
    pen.spot(x0, y0, x1, y1, 'PANE')
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.0, 14, sweep=age / 0.9 if age < 0.9 else None)
    left, y = x0 + 20 * ui, y1 - 30 * ui
    pen.text(left, y, "BONDS STRONGEST WITH", 9 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1.2 * ui)
    unit = "kJ/mol"
    pen.text(x1 - 20 * ui - pen.wide(unit, 9 * ui), y, unit, 9 * ui, (*SOFT, 1))
    y -= 10 * ui
    most = max([v for _s, v in rows], default=1)
    for k, (symbol, energy) in enumerate(rows):
        other = elements.FIND[symbol]
        how = bonds.kind(e, other)
        shade, lit, on = BONDS[how], cv._lit(('BOND', symbol)), chosen == symbol
        low, middle = y - gap, y - gap / 2
        if low < y0:
            break
        if lit > 0.01 or on:
            pen.box(x0 + 10 * ui, low + 1 * ui, x1 - 10 * ui, y - 1 * ui, (*shade, 0.10 + 0.10 * lit + (0.10 if on else 0)), 6 * ui, (*shade, 0.8) if on else None)
        r = min(gap * 0.46, 15 * ui)
        holo.cell(pen, left + r, middle, r, elements.KINDS[other.kind][1], max(lit, 0.4 if on else 0.0), cv.now['clock'], 0.4, deep=False)
        pen.text(left + r - pen.wide(symbol, r * 0.85, 0, True) / 2, middle - r * 0.30, symbol, r * 0.85, (*INK, 1), True)
        a, value = left + 2 * r + 10 * ui, str(energy)
        end = x1 - 20 * ui - pen.wide(value, 11.5 * ui, 0, True)
        pen.text(end, middle + 0.5 * ui, value, 11.5 * ui, (*INK, 1), True)
        pen.text(a, middle + 0.5 * ui, pen.fit(other.name if symbol != e.symbol else "Its own kind", 11.5 * ui, end - a - 8 * ui, 0, on), 11.5 * ui, (*_mix(INK, SOFT, 0.1), 1), on)
        grow = _smooth((age - 0.15 - 0.05 * k) / 0.5)
        pen.box(a, middle - 8 * ui, x1 - 20 * ui, middle - 5 * ui, (*shade, 0.15), 1.5 * ui)
        pen.box(a, middle - 8 * ui, a + max((x1 - 20 * ui - a) * energy / most * grow, 3 * ui), middle - 5 * ui, (*shade, 0.95), 1.5 * ui)
        pen.spot(x0 + 10 * ui, low, x1 - 10 * ui, y, 'BOND', symbol)
        y = low
    y -= 8 * ui
    for line in lines:
        if y - 16 * ui < y0 + 6 * ui:
            break
        y -= 16 * ui
        pen.text(left, y, line, 11 * ui, (*_mix(INK, SOFT, 0.35), 1))
    pen.fade = 1.0
