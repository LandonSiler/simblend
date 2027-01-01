# SPDX-License-Identifier: GPL-3.0-or-later
"""The colors of SimBlend's views. Every page is painted in the colors of the first theme, and another theme changes them while they are drawn.

A theme is a few named colors, from a JSON file or from a theme file of Blender (.xml). No bpy and no gpu, so it can move to other programs.
"""
import json
import os
import re
import xml.etree.ElementTree as tree

import numpy as np

COLORS = {          # name: what it is for
    'paper': "the brightest surface, such as cards", 'panel': "the lower end of a surface", 'ink': "text", 'soft': "quiet text",
    'accent': "lines, edges and what is chosen", 'warm': "what needs attention"}
FIRST = {'name': "Hologram", 'about': "White with light blue glass", 'paper': (1, 1, 1), 'panel': (0.84, 0.925, 0.98), 'ink': (0.1, 0.19, 0.3), 'soft': (0.4, 0.5, 0.61),
         'accent': (0.16, 0.68, 0.92), 'warm': (1.0, 0.42, 0.18), 'sky': None, 'grid': None}
BUILT = {
    'HOLOGRAM': FIRST,
    'NIGHT': {'name': "Night Hologram", 'about': "Deep blue glass with bright lines", 'paper': (0.075, 0.105, 0.17), 'panel': (0.045, 0.065, 0.115), 'ink': (0.90, 0.96, 1.0),
              'soft': (0.57, 0.69, 0.82), 'accent': (0.22, 0.80, 1.0), 'warm': (1.0, 0.52, 0.28), 'sky': ((0.05, 0.17, 0.27), (0.06, 0.09, 0.24), (0.15, 0.08, 0.27)), 'grid': (0.28, 0.66, 0.92)},
    'STUDIO': {'name': "Studio", 'about': "Dark grey with amber, like an audio plugin", 'paper': (0.17, 0.17, 0.18), 'panel': (0.115, 0.115, 0.125), 'ink': (0.94, 0.93, 0.91),
               'soft': (0.64, 0.63, 0.61), 'accent': (1.0, 0.68, 0.24), 'warm': (1.0, 0.38, 0.28), 'sky': ((0.16, 0.15, 0.14), (0.13, 0.13, 0.15), (0.19, 0.15, 0.11)), 'grid': (0.62, 0.55, 0.45)},
}
FOLLOW = 'BLENDER'
LUMA = np.array((0.299, 0.587, 0.114), np.float32)
MOST = 200_000      # bytes of a theme file


class ThemeError(ValueError):
    pass


def light(color):
    return float(np.dot(np.asarray(color[:3], np.float32), LUMA))


def _mix(a, b, k):
    return tuple(float(x + (y - x) * k) for x, y in zip(a, b))


def finish(rows):
    """A whole theme from some of its colors. What is missing is made from the others."""
    out = {'name': str(rows.get('name') or "Theme")[:40], 'about': str(rows.get('about') or "")[:120]}
    for key in COLORS:
        if key in rows:
            out[key] = color_of(rows[key])
    for key in ('paper', 'ink'):
        if key not in out:
            raise ThemeError(f"The theme has no color \"{key}\"")
    if abs(light(out['paper']) - light(out['ink'])) < 0.25:
        raise ThemeError("Text would be hard to read: \"ink\" and \"paper\" are too close")
    dark = light(out['paper']) < light(out['ink'])
    out.setdefault('panel', _mix(out['paper'], (0, 0, 0), 0.3) if dark else _mix(out['paper'], out['ink'], 0.08))
    out.setdefault('soft', _mix(out['ink'], out['paper'], 0.38))
    out.setdefault('accent', FIRST['accent'])
    out.setdefault('warm', FIRST['warm'])
    sky = rows.get('sky')
    if sky is not None:
        if not isinstance(sky, (list, tuple)) or len(sky) != 3:
            raise ThemeError("\"sky\" needs three colors")
        out['sky'] = tuple(color_of(c) for c in sky)
    else:
        out['sky'] = tuple(_mix(out['panel' if dark else 'paper'], out['accent'], k) for k in ((0.16, 0.07, 0.11) if dark else (0.25, 0.1, 0.17)))
    out['grid'] = color_of(rows['grid']) if rows.get('grid') is not None else _mix(out['accent'], out['ink'], 0.25)
    return out


def color_of(value):
    """(red, green, blue) from 0 to 1, from #rrggbb or three numbers."""
    if isinstance(value, str):
        found = re.fullmatch(r"#?([0-9a-fA-F]{6})([0-9a-fA-F]{2})?", value.strip())
        if found:
            return tuple(int(found[1][k:k + 2], 16) / 255 for k in (0, 2, 4))
    elif isinstance(value, (list, tuple)) and len(value) in {3, 4} and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in value):
        return tuple(float(x) for x in value[:3])
    raise ThemeError(f"\"{str(value)[:30]}\" is not a color. Write it as #rrggbb")


def load(path):
    """Read a theme from a JSON file, or from a theme file of Blender."""
    try:
        if os.path.getsize(path) > MOST:
            raise ThemeError("This file is too large for a theme")
        with open(path, encoding='utf-8') as file:
            text = file.read()
    except (OSError, UnicodeDecodeError) as err:
        raise ThemeError("This file can't be read") from err
    name = os.path.splitext(os.path.basename(path))[0].replace("_", " ").strip().title()
    if path.lower().endswith(".xml"):
        return finish({'name': name, 'about': "From a theme of Blender", **_from_xml(text)})
    try:
        rows = json.loads(text)
    except ValueError as err:
        raise ThemeError("This is not a theme: a theme is a .json file or an .xml theme of Blender") from err
    if not isinstance(rows, dict):
        raise ThemeError("This file holds no theme")
    return finish({'name': name, **rows})


def text_of(theme):
    """A theme as JSON, to change it in any text editor."""
    code = lambda c: "#" + "".join(f"{round(min(max(x, 0), 1) * 255):02x}" for x in c)
    full = finish({k: v for k, v in theme.items() if v is not None})
    return json.dumps({'name': full['name'], 'about': full['about'], **{k: code(full[k]) for k in COLORS}, 'sky': [code(c) for c in full['sky']], 'grid': code(full['grid'])}, indent=2)


def _from_xml(text):
    """The colors of a theme file of Blender that stand for ours."""
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ThemeError("This file holds more than a theme")
    try:
        root = tree.fromstring(text)
    except tree.ParseError as err:
        raise ThemeError("This is no theme of Blender") from err
    if root.find('Theme') is None:
        raise ThemeError("This is no theme of Blender")

    def find(places, *names):
        """The first color with one of these names below a path of elements."""
        here = [root]
        for place in places:
            here = [sub for one in here for sub in one.iter(place)]
        for name in names:
            for one in here:
                for sub in one.iter():
                    if name in sub.attrib and re.fullmatch(r"#[0-9a-fA-F]{6,8}", sub.attrib[name]):
                        return color_of(sub.attrib[name])
        return None
    return from_blender(find)


def from_blender(find):
    """find((element, ...), attribute, ...) gives a color of a Blender theme, or None."""
    back, text = find(('properties', 'space'), 'back') or find(('node_editor', 'space'), 'back'), find(('wcol_regular',), 'text')
    back, text = back or (0.19, 0.19, 0.19), text or (0.9, 0.9, 0.9)        # a file leaves out what is the same as in Blender Dark
    dark = light(back) < 0.5
    if abs(light(text) - light(back)) < 0.35:
        text = (0.92, 0.92, 0.92) if dark else (0.1, 0.1, 0.1)
    accent = find(('wcol_toggle',), 'inner_sel') or find(('wcol_radio',), 'inner_sel') or FIRST['accent']
    if abs(light(accent) - light(back)) < 0.12 or max(accent) - min(accent) < 0.08:     # a grey or hidden one would not stand out
        accent = FIRST['accent']
    return {'paper': _mix(back, (1, 1, 1), 0.07 if dark else 0.6), 'panel': back, 'ink': text, 'soft': _mix(text, back, 0.36), 'accent': accent}


# ---- changing colors

class Paint:
    """Turns the colors of the first theme into those of another one. Kinds of parts and wires keep their hue, and text stays readable on its ground."""

    def __init__(self, theme):
        self.theme, self.plain = theme, theme is FIRST
        self.dark = light(theme['paper']) < light(theme['ink'])
        keys = ('ink', 'soft', 'panel', 'paper')
        self.at = np.array([light(FIRST[k]) for k in keys], np.float32)
        self.old = np.array([FIRST[k] for k in keys], np.float32)
        self.new = np.array([theme[k] for k in keys], np.float32)
        self.leads = [(np.array(FIRST[k], np.float32), np.array(theme[k], np.float32)) for k in ('accent', 'warm') if tuple(FIRST[k]) != tuple(theme[k])]
        self.kept, self.table = {}, None

    def _ground(self, level, table):
        return np.stack([np.interp(level, self.at, table[:, k]) for k in range(3)], -1)

    def _work(self, rgb):
        level = rgb @ LUMA
        off = rgb - self._ground(level, self.old)
        strong = np.linalg.norm(off, axis=1)
        out = self._ground(level, self.new) + off
        if self.dark:       # full colors stay as bright as they are, or they would sink into the dark
            bright = self._ground(level, self.old) + off
            lift = np.clip(0.5 - bright @ LUMA, 0, 0.5)[:, None]
            out += (bright + lift - out) * np.clip((strong - 0.22) / 0.3, 0, 1)[:, None]
        for old, new in self.leads:        # the accent and the warm color become those of the theme, and so do their mixtures with the greys
            lead = light(old)
            way = old - self._ground(np.float32(lead), self.old)
            long = float(np.linalg.norm(way))
            share = np.clip(((off @ way) / np.maximum(strong * long, 1e-6) - 0.955) / 0.03, 0, 1) * np.clip((strong - 0.01) / 0.02, 0, 1)
            k = np.clip(strong / long, 0.0, 0.999)
            ground = self._ground(np.clip((level - k * lead) / (1 - k), self.at[0], self.at[-1]), self.new)
            out += (ground + (new - ground) * k[:, None] - out) * share[:, None]
        return np.clip(out, 0, 1)

    def many(self, colors):
        """An array of (n, 4). Looked up in a table with 64 steps of each color, as this is asked for with every drawing."""
        if self.plain or not len(colors):
            return colors
        if self.table is None:
            steps = np.linspace(0, 1, 64, dtype=np.float32)
            self.table = self._work(np.stack(np.meshgrid(steps, steps, steps, indexing='ij'), -1).reshape(-1, 3)).astype(np.float32)
        spot = (np.clip(colors[:, :3], 0, 1) * 63 + 0.5).astype(np.int32)
        out = np.empty((len(colors), 4), np.float32)
        out[:, :3] = self.table[(spot[:, 0] * 64 + spot[:, 1]) * 64 + spot[:, 2]]
        out[:, 3] = colors[:, 3]
        return out

    def one(self, color):
        if self.plain:
            return color
        found = self.kept.get(color)
        if found is None:
            if len(self.kept) > 4000:
                self.kept.clear()
            found = self.kept[color] = (*(float(x) for x in self._work(np.array([color[:3]], np.float32))[0]), *color[3:])
        return found


NONE = Paint(FIRST)
now = {'paint': NONE}        # what the views are painted in
