# SPDX-License-Identifier: GPL-3.0-or-later
"""Fluid styles by name: ready-made ones, those of packs and those the user saved."""
import json
import os

import bpy
import bpy.utils.previews

from . import look, packs

PICTURES = os.path.join(os.path.dirname(__file__), "pictures")


def _path(create=False):
    """The file in Blender's own folder for this add-on, which updates leave alone."""
    try:
        folder = bpy.utils.extension_path_user(__package__, create=create)
    except ValueError:      # installed the old way, not as an extension
        folder = os.path.join(bpy.utils.user_resource('CONFIG', create=create), "flow_sim")
        if create:
            os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "styles.json")


_cache = [None, {}]


def saved():
    path = _path()
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return {}
    if _cache[0] != stamp:
        try:
            with open(path, encoding='utf-8') as file:
                data = json.load(file)
            _cache[1] = {str(k): v for k, v in data.items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            _cache[1] = {}
        _cache[0] = stamp
    return _cache[1]


def from_packs():
    return {name: settings for pack in packs.packs().values()
            for name, settings in getattr(pack, 'styles', {}).items()}


def every():
    out = dict(look.STYLES)
    for more in (from_packs(), saved()):
        out.update((k, v) for k, v in more.items() if k not in out)
    return out


def picture(name):
    """The ready-made style whose picture stands for this one."""
    for style in look.STYLES:
        if name in (style, f"Surprise ({style})"):
            return style
    like = every().get(name, {}).get('picture')
    if like in look.STYLES:
        return like
    movers = every().get(name, {}).get('contents')
    return next((s for s, v in look.STYLES.items() if v.get('contents') == movers), "Particles")


_pictures = None
_items = []         # Blender needs the text of a changing list to stay in memory


def gallery():
    """The styles as items with pictures, for a list to pick from."""
    fresh = []
    for name in every():
        like, icon = picture(name), 0
        if _pictures is not None:
            if like not in _pictures:
                path = os.path.join(PICTURES, like.lower().replace(' ', '_') + ".png")
                _pictures.load(like, path, 'IMAGE')
            icon = _pictures[like].icon_id
        fresh.append((name, name, "", icon, len(fresh)))
    if fresh != _items:
        _items[:] = fresh
    return _items


def start():
    global _pictures
    _pictures = bpy.utils.previews.new()


def stop():
    global _pictures
    bpy.utils.previews.remove(_pictures)
    _pictures = None


def _write(data):
    with open(_path(create=True), 'w', encoding='utf-8') as file:
        json.dump(data, file, indent=2)
    _cache[0] = None


def save(name, settings):
    if not name:
        raise ValueError("Give the style a name")
    if name in look.STYLES or name in from_packs():
        raise ValueError(f"{name} is a ready-made style. Choose another name")
    _write({**saved(), name: settings})


def remove(name):
    _write({k: v for k, v in saved().items() if k != name})
