# SPDX-License-Identifier: GPL-3.0-or-later
"""Finds, loads and keeps the extensions of SimBlend. extend_view.py is their page, and API.md tells how to write one.

An extension is a folder with flow_extension.toml and an __init__.py that has register() and unregister(). Those that come with
SimBlend are in its extensions folder. What the user installs is in a folder that updates leave alone, and its code does not
run before the user has allowed exactly these files.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
import traceback
import zipfile

import bpy

VERSION = 1             # of what an extension can count on. Goes up only when something that worked before stops working
SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extensions")
ABOUT = "flow_extension.toml"
LARGEST, MANY = 64 << 20, 4000      # bytes and files of an extension that is installed
TEXTS = {'name': 60, 'line': 140, 'about': 4000, 'author': 80, 'icon': 20}
_loaded = {}            # {id: module}
_faults = {}            # {id: (short, whole text)}
_state = {'rows': None, 'told': None}


class ExtensionError(ValueError):
    """Something about an extension that the user has to hear."""


class FlowExtensionSettings(bpy.types.PropertyGroup):
    """The settings of all extensions. Each one gets a group of its own here while it is on."""


def prefs():
    entry = bpy.context.preferences.addons.get(__package__)
    return entry.preferences if entry else None


# ---- folders

def _place(name):
    try:
        path = bpy.utils.extension_path_user(__package__, path=name, create=True)
    except ValueError:          # not installed as an extension of Blender
        path = bpy.utils.user_resource('DATAFILES', path=os.path.join("flow_network", name), create=True)
    return path


def home():
    """Where installed extensions are."""
    return _place("extensions")


def folder(key, name=""):
    """A folder in which an extension can keep files. It stays when SimBlend or the extension is updated."""
    path = os.path.join(_place("extension_data"), _proper(key), name)
    os.makedirs(path, exist_ok=True)
    return path


def _proper(key):
    if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]{2,39}", key):
        raise ExtensionError("The id of an extension has 3 to 40 small letters, digits and _, and begins with a letter")
    return key


# ---- what the user chose

def _told():
    if _state['told'] is None:
        try:
            with open(os.path.join(_place(""), "extensions.json"), encoding="utf-8") as file:
                row = json.load(file)
        except (OSError, ValueError):
            row = {}
        row = row if isinstance(row, dict) else {}
        _state['told'] = {name: row[name] if isinstance(row.get(name), dict) else {} for name in ('on', 'allowed')}
    return _state['told']


def _note(name, key, value):
    table = _told()[name]
    if value is None:
        table.pop(key, None)
    else:
        table[key] = value
    path = os.path.join(_place(""), "extensions.json")
    with open(path + ".new", "w", encoding="utf-8") as file:
        json.dump(_told(), file, indent=1, sort_keys=True)
    os.replace(path + ".new", path)


def digest(path):
    """A value that changes with any file of an extension."""
    found = hashlib.sha256()
    for root, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(files):
            full = os.path.join(root, name)
            with open(full, "rb") as file:
                body = file.read()
            found.update(f"{os.path.relpath(full, path).replace(os.sep, '/')}\0{len(body)}\0".encode())
            found.update(body)
    return found.hexdigest()


# ---- what there is

def _number(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:4])


def _about(path):
    """What an extension says about itself. Raises ExtensionError."""
    try:
        with open(os.path.join(path, ABOUT), "rb") as file:
            row = tomllib.load(file)
    except OSError as err:
        raise ExtensionError(f"{ABOUT} can't be read") from err
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as err:
        raise ExtensionError(f"{ABOUT} has a mistake: {err}") from err
    key, api = _proper(row.get('id')), row.get('api')
    if not isinstance(row.get('version'), str) or not _number(row['version']):
        raise ExtensionError(f"{ABOUT} has no version, such as \"1.0.0\"")
    if not isinstance(api, int) or isinstance(api, bool) or api < 1:
        raise ExtensionError(f"{ABOUT} does not say which api it needs, such as api = {VERSION}")
    if not os.path.isfile(os.path.join(path, "__init__.py")):
        raise ExtensionError("It has no __init__.py")
    out = {name: str(row.get(name, "")).strip()[:most] for name, most in TEXTS.items()}
    out['name'] = " ".join(out['name'].split()) or key
    return {**out, 'id': key, 'version': row['version'].strip()[:20], 'api': api, 'start': row.get('start') is True, 'path': path}


def rows(fresh=False):
    """[what an extension says about itself, with 'own' for those that the user installed]. The newest one counts where two have the same id."""
    if _state['rows'] is None or fresh:
        found = {}
        for own, place in ((False, SHIPPED), (True, home())):
            for name in sorted(os.listdir(place)):
                path = os.path.join(place, name)
                if not os.path.isfile(os.path.join(path, ABOUT)):
                    continue
                try:
                    row = {**_about(path), 'own': own}
                    if row['id'] != name:
                        raise ExtensionError(f"Its folder has to have the name {row['id']}")
                except ExtensionError as err:
                    if name in found or not re.fullmatch(r"[a-z][a-z0-9_]{2,39}", name):
                        continue
                    row = {**dict.fromkeys(TEXTS, ""), 'id': name, 'name': name, 'version': "", 'api': 0, 'start': False, 'path': path, 'own': own, 'broken': str(err)}
                if name not in found or _number(row['version']) > _number(found[name]['version']):
                    found[name] = row
        _state['rows'] = sorted(found.values(), key=lambda r: (r['own'], r['name'].lower()))
    return _state['rows']


def find(key):
    return next((r for r in rows() if r['id'] == key), None)


def separate(key):
    """The module of a separate add-on that does the same, from before SimBlend had extensions."""
    return next((name for name in bpy.context.preferences.addons.keys() if name.rpartition(".")[2] == key), None)


def is_on(key):
    return key in _loaded


def wanted(row):
    return _told()['on'].get(row['id'], row['start'] and not row['own'])


def allowed(row):
    return not row['own'] or _told()['allowed'].get(row['id']) == digest(row['path'])


def fault(key):
    """(short, whole text) of what went wrong, or None."""
    row = find(key)
    if row and row.get('broken'):
        return row['broken'], ""
    return _faults.get(key)


def state(row):
    """'ON', 'OFF', 'FAULT', 'ASK' (its files are new, and the user has not allowed them) or 'SEPARATE' (runs as an add-on of its own)."""
    key = row['id']
    if separate(key):
        return 'SEPARATE'
    if key in _loaded:
        return 'ON'
    if fault(key):
        return 'FAULT'
    # Reading all of its files takes too long for each time that the page is drawn
    if 'allowed' not in row:
        row['allowed'] = allowed(row)
    return 'OFF' if row['allowed'] else 'ASK'


# ---- on and off

def _name(key):
    return f"{__package__}.extensions.{key}"


def settings(key):
    """The settings of an extension, or None while it is off or has none."""
    own = prefs()
    return getattr(own.extensions, key, None) if own and key in _loaded and hasattr(FlowExtensionSettings, key) else None


def _drop(key, module):
    """Take an extension out again, as far as it goes."""
    from . import added
    added.drop(key)
    whole = ""
    try:
        if module is not None and hasattr(module, 'unregister'):
            module.unregister()
    except Exception:       # noqa: BLE001  whatever it does wrong, the others go on
        whole = traceback.format_exc()
    kind = getattr(module, 'Settings', None)
    if hasattr(FlowExtensionSettings, key):
        delattr(FlowExtensionSettings, key)
    if kind is not None and getattr(kind, 'is_registered', False):
        bpy.utils.unregister_class(kind)
    for name in [n for n in sys.modules if n == _name(key) or n.startswith(_name(key) + ".")]:
        del sys.modules[name]
    return whole


def load(row):
    """Start an extension. Returns whether that worked."""
    key, module = row['id'], None
    if key in _loaded:
        return True
    _faults.pop(key, None)
    if row.get('broken'):
        return False
    if row['api'] > VERSION:
        _faults[key] = "It needs a newer version of SimBlend", ""
        return False
    if not allowed(row):
        return False
    try:
        spec = importlib.util.spec_from_file_location(_name(key), os.path.join(row['path'], "__init__.py"), submodule_search_locations=[row['path']])
        module = importlib.util.module_from_spec(spec)
        sys.modules[_name(key)] = module
        spec.loader.exec_module(module)
        kind = getattr(module, 'Settings', None)
        if kind is not None:
            bpy.utils.register_class(kind)
            setattr(FlowExtensionSettings, key, bpy.props.PointerProperty(type=kind))
        _loaded[key] = module
        module.register()
    except (Exception, SystemExit) as err:      # noqa: BLE001  a broken extension must not stop SimBlend
        whole = traceback.format_exc()
        _loaded.pop(key, None)
        _drop(key, module)
        _faults[key] = f"{type(err).__name__}: {err}"[:300], whole
        print(f"SimBlend could not start the extension {key}:\n{whole}")
        return False
    return True


def unload(key):
    module = _loaded.pop(key, None)
    if module is not None:
        whole = _drop(key, module)
        if whole:
            print(f"The extension {key} did not end cleanly:\n{whole}")


def switch(key, on):
    """Turn an extension on or off, and remember it. Raises ExtensionError when it can't be turned on."""
    row = find(key)
    if row is None:
        raise ExtensionError(f"There is no extension {key!r}")
    if on:
        if separate(key):
            raise ExtensionError("It runs as a separate add-on already. Press Move Over")
        if not allowed(row):
            raise ExtensionError("Its files are new, so allow them first")
        _note('on', key, True)
        if not load(row):
            raise ExtensionError(fault(key)[0])
    else:
        _note('on', key, False)
        _faults.pop(key, None)
        unload(key)


def allow(key):
    """The user has said that the files of this extension, as they are now, may run."""
    row = find(key)
    if row and row['own']:
        for root, dirs, _files in os.walk(row['path']):     # nothing that was compiled from other files
            if "__pycache__" in dirs:
                dirs.remove("__pycache__")
                shutil.rmtree(os.path.join(root, "__pycache__"), ignore_errors=True)
        _note('allowed', key, digest(row['path']))
        row.pop('allowed', None)


def reload(key):
    """Start it again from its files, for those who write one."""
    row, on = None, key in _loaded
    unload(key)
    rows(True)
    row = find(key)
    if on and row and allowed(row):
        load(row)


# ---- install and remove

def _inside(pack):
    """The folder in a zip that holds the extension. Checks that everything stays in that folder."""
    infos = [i for i in pack.infolist() if not i.is_dir() and "__pycache__" not in i.filename and not i.filename.startswith("__MACOSX/")]
    if len(infos) > MANY or sum(i.file_size for i in infos) > LARGEST:
        raise ExtensionError("It is too large for an extension")
    names = [i.filename.replace("\\", "/") for i in infos]
    for info, name in zip(infos, names):
        if name.startswith("/") or ":" in name or ".." in name.split("/") or (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise ExtensionError("The zip has files that would land outside of its folder")
    spots = sorted((n[:-len(ABOUT)] for n in names if n.rpartition("/")[2] == ABOUT and n.count("/") <= 1), key=len)
    if not spots:
        if any(n.rpartition("/")[2] == "blender_manifest.toml" for n in names):
            raise ExtensionError("This is an add-on for Blender, not an extension for SimBlend. Install it in Blender's preferences")
        raise ExtensionError(f"This is no extension for SimBlend, because it has no {ABOUT}")
    return [(info, name[len(spots[0]):]) for info, name in zip(infos, names) if name.startswith(spots[0])]


def install(path):
    """Put the extension in a zip into the user's folder. It stays off until the user allows it. Returns its id."""
    work = tempfile.mkdtemp(prefix=".new_", dir=home())
    try:
        try:
            with zipfile.ZipFile(path) as pack:
                for info, name in _inside(pack):
                    goal = os.path.join(work, *name.split("/"))
                    os.makedirs(os.path.dirname(goal), exist_ok=True)
                    with pack.open(info) as source, open(goal, "wb") as target:
                        shutil.copyfileobj(source, target)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as err:
            raise ExtensionError(f"The zip can't be read: {err}") from err
        row = _about(work)
        key, old = row['id'], find(row['id'])
        if old and not old['own'] and _number(row['version']) <= _number(old['version']):
            raise ExtensionError(f"{old['name']} {old['version']} comes with SimBlend and is not older than this one")
        if row['api'] > VERSION:
            raise ExtensionError("It needs a newer version of SimBlend")
        unload(key)
        _faults.pop(key, None)
        goal = os.path.join(home(), key)
        shutil.rmtree(goal, ignore_errors=True)
        shutil.rmtree(os.path.join(work, "__pycache__"), ignore_errors=True)
        os.rename(work, goal)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    rows(True)
    return key


def remove(key):
    """Delete an extension that the user installed. What it kept in its own folder stays."""
    row = find(key)
    if row is None or not row['own']:
        raise ExtensionError("Only extensions that you installed can be removed")
    unload(key)
    _faults.pop(key, None)
    shutil.rmtree(row['path'])
    for name in ('on', 'allowed'):
        _note(name, key, None)
    rows(True)
    row = find(key)         # the one that comes with SimBlend counts again
    if row and wanted(row) and not separate(key):
        load(row)


# ---- from separate add-ons

def move_over(key):
    """Turn a separate add-on off and take its place, with its settings and files."""
    name, row = separate(key), find(key)
    if name is None or row is None:
        return
    old = bpy.context.preferences.addons[name].preferences
    kept = {p.identifier: getattr(old, p.identifier) for p in old.bl_rna.properties
            if not p.is_readonly and p.identifier not in {'bl_idname', 'rna_type'} and p.type in {'BOOLEAN', 'INT', 'FLOAT', 'STRING', 'ENUM'}} if old else {}
    unload(key)
    bpy.ops.preferences.addon_disable(module=name)
    try:
        before = bpy.utils.extension_path_user(name, path="", create=False)
    except ValueError:
        before = ""
    if before and os.path.isdir(before):
        shutil.copytree(before, folder(key), dirs_exist_ok=True)
    switch(key, True)
    new = settings(key)
    for one, value in kept.items():
        if new is not None and one in new.bl_rna.properties:
            try:
                setattr(new, one, value)
            except (TypeError, ValueError):     # a choice that is gone
                pass
    save()


def save():
    """Keep the settings, as Blender does by itself only for its own."""
    bpy.context.preferences.is_dirty = True


def _older(key):
    """Whether a separate add-on is older than what comes with SimBlend. One without a number that can be read counts as old."""
    name, row = separate(key), find(key)
    if name is None or row is None or row['own'] or row.get('broken'):
        return False
    try:
        import addon_utils
        module = sys.modules.get(name)
        there = tuple(addon_utils.module_bl_info(module).get('version', ())) if module else ()
    except Exception:       # noqa: BLE001  whatever an old add-on says about itself
        there = ()
    return there < _number(row['version'])


def replace_old():
    """Take the place of our own separate add-ons from before 0.20. While they are on, the ones that come with SimBlend can't start,
    so nothing that was improved since then would arrive. Their settings and files come along. Returns the ids."""
    done = []
    for row in list(rows()):
        key = row['id']
        if not _older(key):
            continue
        try:
            move_over(key)
            done.append(key)
            print(f"SimBlend turned off the old separate add-on {row['name']} and uses its own newer one")
        except Exception:   # noqa: BLE001  the old one stays, and its page offers Move Over
            print(f"SimBlend could not replace the old add-on {key}:\n{traceback.format_exc()}")
    return done


def _replace_later():
    replace_old()


# ----

def _begin():
    """Start what is on. The settings are there only once SimBlend itself is."""
    for row in list(rows(True)):
        if wanted(row) and not separate(row['id']):
            load(row)


def start():
    _state.update(rows=None, told=None)
    _begin()
    # Blender turns its add-ons on one after the other, and none can be turned off while that goes on
    bpy.app.timers.register(_replace_later, first_interval=0.5, persistent=True)


def stop():
    if bpy.app.timers.is_registered(_replace_later):
        bpy.app.timers.unregister(_replace_later)
    for key in reversed(list(_loaded)):
        unload(key)
    _faults.clear()
    _state.update(rows=None, told=None)
