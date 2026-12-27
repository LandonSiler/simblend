# SPDX-License-Identifier: GPL-3.0-or-later
"""Where extension packs plug in, and source configuration files.

A pack is a separate add-on. The list of packs lives on a Blender type, so a
pack can load before or after this add-on and neither has to import the other:

    packs = getattr(bpy.types.WindowManager, 'flow_packs', None)
    if packs is None:
        packs = bpy.types.WindowManager.flow_packs = {}
    packs['my_pack'] = MyPack()

PACKS.md describes what a pack object can provide.
"""
import json

import bpy

API = 1


def _all():
    found = getattr(bpy.types.WindowManager, 'flow_packs', None)
    if found is None:
        found = bpy.types.WindowManager.flow_packs = {}
    return found


def packs():
    """Usable packs, by id."""
    return {k: p for k, p in _all().items() if getattr(p, 'api', None) == API}


def behaviors():
    """What tanks can do beyond holding fluid: {full id: (pack, label, description)}."""
    return {f"{k}.{key}": (p, label, text)
            for k, p in packs().items() for key, label, text in p.behaviors}


def examples():
    return {f"{k}.{key}": (label, build)
            for k, p in packs().items() for key, label, build in getattr(p, 'examples', ())}


def pack_of(obj):
    """The pack that a tank's behavior comes from, or None."""
    return behaviors().get(obj.flow_part.behavior, (None,))[0]


def color(name):
    for pack in packs().values():
        found = pack.color(name) if hasattr(pack, 'color') else None
        if found:
            return found
    return None


def save_configuration(path, name, sources, reactions):
    data = {
        'format': 1, 'name': name,
        'sources': [{'chemical': s.chemical, 'amount': s.amount, 'kind': s.kind}
                    for s in sources],
        'reactions': [{'equation': r.equation, 'rate': r.rate, 'instant': r.instant}
                      for r in reactions if r.use],
    }
    with open(path, 'w', encoding='utf-8') as file:
        json.dump(data, file, indent=2)


def load_configuration(path):
    """Return (sources, reactions) as lists of dicts. Raises ValueError when unusable."""
    try:
        with open(path, encoding='utf-8') as file:
            data = json.load(file)
        if data['format'] != 1:
            raise ValueError("It was made for another version")
        sources = [{'chemical': str(s['chemical']), 'amount': float(s['amount']),
                    'kind': str(s.get('kind', 'GRAMS'))} for s in data.get('sources', [])]
        reactions = [{'equation': str(r['equation']), 'rate': float(r.get('rate', 1)),
                      'instant': bool(r.get('instant', False))}
                     for r in data.get('reactions', [])]
        if any(s['kind'] not in {'GRAMS', 'PERCENT'} for s in sources):
            raise ValueError("A source kind must be GRAMS or PERCENT")
    except OSError as err:
        raise ValueError(f"Could not open the file: {err}") from err
    except (KeyError, TypeError, AttributeError, ValueError) as err:
        raise ValueError(f"This is not a usable configuration file: {err}") from err
    return sources, reactions
