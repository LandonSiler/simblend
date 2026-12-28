# SPDX-License-Identifier: GPL-3.0-or-later
"""Styles of the fluid and the electricity by name: ready-made ones, those of packs and those the user saved."""
import json
import os

import bpy
import bpy.utils.previews

from . import look, packs

PICTURES = os.path.join(os.path.dirname(__file__), "pictures")


FILES = {'FLUID': "styles.json", 'ELECTRIC': "power_styles.json"}


def _path(domain, create=False):
    """The file in Blender's own folder for this add-on, which updates leave alone."""
    try:
        folder = bpy.utils.extension_path_user(__package__, create=create)
    except ValueError:      # installed the old way, not as an extension
        folder = os.path.join(bpy.utils.user_resource('CONFIG', create=create), "flow_sim")
        if create:
            os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, FILES[domain])


_cache = {}


def saved(domain='FLUID'):
    path = _path(domain)
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return {}
    if _cache.get(domain, (None,))[0] != stamp:
        try:
            with open(path, encoding='utf-8') as file:
                data = json.load(file)
            data = {str(k): v for k, v in data.items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            data = {}
        _cache[domain] = stamp, data
    return _cache[domain][1]


def from_packs(domain='FLUID'):
    key = 'styles' if domain == 'FLUID' else 'power_styles'
    return {name: settings for pack in packs.packs().values()
            for name, settings in getattr(pack, key, {}).items()}


def every(domain='FLUID'):
    out = dict(look.READY[domain])
    for more in (from_packs(domain), saved(domain)):
        out.update((k, v) for k, v in more.items() if k not in out)
    return out


def picture(name, domain='FLUID'):
    """The ready-made style whose picture stands for this one."""
    ready = look.READY[domain]
    for style in ready:
        if name in (style, f"Surprise ({style})"):
            return style
    found = every(domain).get(name, {})
    if found.get('picture') in ready:
        return found['picture']
    return next((s for s, v in ready.items() if v.get('contents') == found.get('contents')),
                next(iter(ready)))


_pictures = None
_items = {}         # Blender needs the text of a changing list to stay in memory


def gallery(domain='FLUID'):
    """The styles as items with pictures, for a list to pick from."""
    fresh = []
    for name in every(domain):
        like, icon = picture(name, domain), 0
        if _pictures is not None:
            if like not in _pictures:
                path = os.path.join(PICTURES, like.lower().replace(' ', '_') + ".png")
                _pictures.load(like, path, 'IMAGE')
            icon = _pictures[like].icon_id
        fresh.append((name, name, "", icon, len(fresh)))
    if fresh != _items.get(domain):
        _items[domain] = fresh
    return _items[domain]


def start():
    global _pictures
    _pictures = bpy.utils.previews.new()


def stop():
    global _pictures
    bpy.utils.previews.remove(_pictures)
    _pictures = None


def _write(domain, data):
    with open(_path(domain, create=True), 'w', encoding='utf-8') as file:
        json.dump(data, file, indent=2)
    _cache.pop(domain, None)


def save(name, settings, domain='FLUID'):
    if not name:
        raise ValueError("Give the style a name")
    if name in look.READY[domain] or name in from_packs(domain):
        raise ValueError(f"{name} is a ready-made style. Choose another name")
    _write(domain, {**saved(domain), name: settings})


def remove(name, domain='FLUID'):
    _write(domain, {k: v for k, v in saved(domain).items() if k != name})
