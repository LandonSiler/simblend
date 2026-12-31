# SPDX-License-Identifier: GPL-3.0-or-later
"""Finds a newer SimBlend on GitHub or in a folder of this computer, and installs it when the user says so.

It never installs by itself. github.py is the part that uses the internet, and only while Blender allows that. The files are looked at in a thread of their own, because a folder can be slow.
A new version has to start in a hidden Blender with settings of its own before it replaces the one that runs. That one is kept as a zip,
and comes back when the new one does not start here either.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import zipfile

import bpy

from . import github
from .pace import steady, timed

KEY = "updates"         # its page in the Sim Config tab
EVERY = 20.0            # seconds between two looks into the folders
ONLINE = 3600.0         # and between two looks on GitHub
LARGEST, MANY = 300_000_000, 5000
FEW = 8                                         # versions that the history shows at first
NAME = re.compile(r"simblend[^/\\]*\.zip", re.IGNORECASE)

_now = {'found': None, 'odd': None, 'thread': None, 'result': None, 'looked': 0.0, 'busy': False,
        'web': None, 'net': None, 'said': None, 'asked': None, 'fault_web': None, 'last': None}
_seen = {}              # path: (size and time, what is in it or why not)


class UpdateError(Exception):
    pass


# ---- this version

def _manifest(place=os.path.dirname(os.path.abspath(__file__))):
    with open(os.path.join(place, "blender_manifest.toml"), "rb") as file:
        return tomllib.load(file)


OWN = _manifest()


def number(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def settings():
    entry = bpy.context.preferences.addons.get(__package__)
    return entry.preferences.updates if entry else None


def _repo():
    """The repository of Blender that SimBlend is in, or None when it was not installed as an extension."""
    parts = __package__.split(".")
    if len(parts) != 3 or parts[0] != "bl_ext":
        return None
    return next((r for r in bpy.context.preferences.extensions.repos if r.module == parts[1]), None)


def managed():
    """Why this can't be used here, or an empty text."""
    repo = _repo()
    if repo is None:
        return "SimBlend was not installed from a zip here, so it can't update itself."
    if repo.use_remote_url:
        return "Blender itself updates this SimBlend, under Get Extensions in its preferences."
    return ""


def downloads():
    if sys.platform == "win32":
        import winreg       # the folder can be on another drive
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                return os.path.expandvars(winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
        except OSError:
            pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


def folders():
    own, out = settings(), []
    if own and own.downloads:
        out.append(downloads())
    if own and own.folder:
        out.append(bpy.path.abspath(own.folder))
    return [f for k, f in enumerate(out) if f not in out[:k]]


# ---- what is in a zip

def news(text, after):
    """The lines of NEWS.md about versions that are newer than that."""
    out, on = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            on = number(line) > after
        elif on and line.startswith("- "):
            out.append(line[2:].strip()[:300])
    return out[:12]


def history(text):
    """All versions of NEWS.md, the newest first: [(version, date as in the file or nothing, headline, [what changed])]."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("## "):
            version, _space, date = line[3:].partition(" ")
            out.append((version, date.strip("() "), [], []))
        elif out and line:
            out[-1][3 if line.startswith("- ") else 2].append(line.removeprefix("- "))
    return [(version, date, " ".join(head), told) for version, date, head, told in out]


def check(path, blender=None):
    """What a zip holds. Raises UpdateError when it is no whole SimBlend that works in this Blender."""
    try:
        with zipfile.ZipFile(path) as pack:
            infos = pack.infolist()
            if len(infos) > MANY or sum(i.file_size for i in infos) > LARGEST:
                raise UpdateError("It is too large to be SimBlend")
            names = {i.filename for i in infos}
            if any(n.startswith("/") or "\\" in n or ":" in n or ".." in n.split("/") for n in names) \
                    or any((i.external_attr >> 16) & 0o170000 == 0o120000 for i in infos):
                raise UpdateError("It has files that would land outside of its folder")
            if not {"blender_manifest.toml", "__init__.py", "nodes.py"} <= names:
                raise UpdateError("It is not SimBlend")
            row = tomllib.loads(pack.read("blender_manifest.toml").decode())
            if row.get('id') != OWN['id'] or row.get('type') != "add-on" or not isinstance(row.get('version'), str) or len(number(row['version'])) != 3:
                raise UpdateError("It is not SimBlend")
            least = number(str(row.get('blender_version_min', "")))
            if least > tuple(blender or bpy.app.version):
                raise UpdateError(f"SimBlend {row['version']} needs Blender {row['blender_version_min']} or newer")
            if pack.testzip():
                raise UpdateError("The zip is damaged, so get it again")
            told = pack.read("NEWS.md").decode("utf-8", "replace") if "NEWS.md" in names else ""
    except UpdateError:
        raise
    except (OSError, EOFError, ValueError, NotImplementedError, RuntimeError, zipfile.BadZipFile, zipfile.zlib.error) as err:
        raise UpdateError("The zip can't be read, or it is not complete yet") from err
    return {'path': path, 'version': row['version'], 'number': number(row['version']), 'news': news(told, number(OWN['version'])),
            'restart': sorted(row.get('wheels', [])) != sorted(OWN.get('wheels', []))}


def newest(places, blender):
    """(the newest zip that is newer than this version or None, why the newest one by its name can't be used or None). Runs in the thread, so no bpy."""
    best, odd = None, None
    for place in places:
        try:
            entries = [e for e in os.scandir(place) if NAME.fullmatch(e.name) and e.is_file()]
        except OSError:
            continue
        for entry in entries:
            try:
                info = entry.stat()
            except OSError:
                continue
            mark = info.st_size, info.st_mtime_ns
            if time.time() - info.st_mtime < 2 and abs(time.time() - info.st_mtime) < 60:       # it may still be written
                continue
            if _seen.get(entry.path, (None,))[0] != mark:
                try:
                    _seen[entry.path] = mark, check(entry.path, blender)
                except UpdateError as err:
                    _seen[entry.path] = mark, str(err)
            row = _seen[entry.path][1]
            if isinstance(row, str):
                if number(entry.name) > number(OWN['version']):
                    odd = f"{entry.name}: {row}"
            elif row['number'] > number(OWN['version']) and (best is None or row['number'] > best['number']):
                best = row
    return best, odd


# ---- looking for it

def _work(places, blender):
    try:
        _now['result'] = newest(places, blender)
    except Exception as err:      # noqa: BLE001  the next look must still come
        print("SimBlend could not look for updates:", err)
        _now['result'] = None, None


def look():
    """Begin to look now."""
    if _now['thread'] and _now['thread'].is_alive() or managed():
        return
    _now['thread'] = threading.Thread(target=_work, args=(folders(), tuple(bpy.app.version)), daemon=True)
    _now['thread'].start()
    _now['looked'] = time.monotonic()
    if not bpy.app.timers.is_registered(_watch):
        bpy.app.timers.register(_watch, first_interval=0.3)


# ---- on GitHub

def online():
    """Whether it may look there."""
    own = settings()
    return bool(own and own.online and bpy.app.online_access and not managed())


def _fetch(repo, token, goal, last, ask, blender):
    try:
        found = github.newest(repo, number(OWN['version']), goal, token, last, ask)
        row = check(found['path'], blender) if found['path'] else None
        if row:
            row['from'] = found['repo']
        _now['said'] = found, row, None
    except (github.GitHubError, UpdateError) as err:
        _now['said'] = last, None, (str(err), getattr(err, 'access', False))
    except Exception as err:        # noqa: BLE001  the next look must still come
        _now['said'] = last, None, (f"{type(err).__name__}: {err}"[:200].replace(token or "\0", "***"), False)


def fetch(ask=False):
    """Begin to look on GitHub now. ask: Git may open its window to sign in."""
    if _now['net'] and _now['net'].is_alive() or not online():
        return
    own = settings()
    goal = bpy.utils.extension_path_user(__package__, path="github", create=True)
    _now['asked'] = time.monotonic()
    _now['net'] = threading.Thread(target=_fetch, args=(own.repo, own.token.strip(), goal, _now['last'], ask, tuple(bpy.app.version)), daemon=True)
    _now['net'].start()
    if not bpy.app.timers.is_registered(_watch):
        bpy.app.timers.register(_watch, first_interval=0.3)


def fetching():
    return bool(_now['net'] and _now['net'].is_alive()) or _now['said'] is not None


def _hear():
    if _now['said'] is not None:
        _now['last'], _now['web'], _now['fault_web'] = _now['said']
        _now['said'] = None
        redraw()


def _again(_self=None, _context=None):
    """The place or the token has changed."""
    _now.update(last=None, web=None, fault_web=None, asked=None)
    redraw()


def looking():
    return bool(_now['thread'] and _now['thread'].is_alive()) or _now['result'] is not None


def _take():
    if _now['result'] is not None:
        old = _now['found'], _now['odd']
        _now['found'], _now['odd'] = _now['result']
        _now['result'] = None
        if (_now['found'], _now['odd']) != old:
            redraw()


@timed("Updates timer")
@steady(30.0)
def _watch():
    own = settings()
    if own is None:
        return None
    if _now['busy']:
        return 1.0
    _take()
    _hear()
    if own.watch and online() and (_now['asked'] is None or time.monotonic() - _now['asked'] >= ONLINE):
        fetch()
    if looking() or fetching():
        return 0.3
    if own.watch and time.monotonic() - _now['looked'] >= EVERY:
        look()
        return 0.3
    return 2.0


def found():
    """The newer version that is there, also when the user skipped it."""
    here, web = _now['found'], _now['web'] if online() else None
    return here if web is None or here and here['number'] > web['number'] else web


def offered():
    """The newer version that the notice shows, or None."""
    row, own = found(), settings()
    return row if row and own and own.watch and own.skip != row['version'] and not _now['busy'] else None


def redraw(_self=None, _context=None):
    if bpy.app.background:
        return
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'NODE_EDITOR', 'PREFERENCES'}:
                area.tag_redraw()
                for region in area.regions:
                    region.tag_redraw()


def draw_notice(layout):
    row = offered()
    if row:
        layout.operator("flow_sim.extensions", text=f"Update to {row['version']}", icon='IMPORT').page = KEY


# ---- keeping what is there

def _place():
    return bpy.utils.extension_path_user(__package__, path="previous", create=True)


def previous():
    """(path, version) of the version from before the last update, or None."""
    if 'back' not in _now:
        _now['back'] = _previous()
    return _now['back']


def _previous():
    try:
        place = _place()
        rows = [(os.path.join(place, n), number(n)) for n in os.listdir(place) if NAME.fullmatch(n)]
    except (OSError, ValueError):
        return None
    rows = [r for r in rows if r[1] != number(OWN['version'])]
    return (rows[0][0], ".".join(map(str, rows[0][1]))) if rows else None


def _pack():
    """Write the version that runs as a zip. Returns its path."""
    here, goal = os.path.dirname(os.path.abspath(__file__)), os.path.join(_place(), f"simblend-{OWN['version']}.zip")
    with zipfile.ZipFile(goal + ".new", "w", zipfile.ZIP_DEFLATED) as pack:
        for root, dirs, files in os.walk(here):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                full = os.path.join(root, name)
                pack.write(full, os.path.relpath(full, here).replace(os.sep, "/"))
    check(goal + ".new")
    os.replace(goal + ".new", goal)
    return goal


def keep(group):
    """The values of a group of settings, with the groups in it."""
    out = {}
    for prop in group.bl_rna.properties:
        name = prop.identifier
        if name in {'rna_type', 'bl_idname', 'name'}:
            continue
        if prop.type == 'POINTER':
            value = getattr(group, name)
            if isinstance(value, bpy.types.PropertyGroup):
                out[name] = keep(value)
        elif not prop.is_readonly and prop.type in {'BOOLEAN', 'INT', 'FLOAT', 'STRING', 'ENUM'}:
            value = getattr(group, name)
            out[name] = tuple(value) if getattr(prop, 'is_array', False) else value
    return out


def give(group, kept):
    """Put such values back, where the settings still exist."""
    for name, value in kept.items():
        if name not in group.bl_rna.properties:
            continue
        if isinstance(value, dict):
            give(getattr(group, name), value)
        elif getattr(group, name) != value:
            try:
                setattr(group, name, value)
            except (TypeError, ValueError):       # a choice that is gone
                pass


# ---- the installation

def _install(path, repo):
    """Let Blender install a zip. Returns why it did not start, or an empty text."""
    package = f"bl_ext.{repo}.{OWN['id']}"
    want = _version_in(path)
    said = ""
    try:
        bpy.ops.extensions.package_install_files(filepath=path, repo=repo, enable_on_install=True)
    except Exception as err:        # noqa: BLE001  whatever it is, the old version has to come back
        said = str(err).strip().split("\n")[0].removeprefix("Error: ")
    module = sys.modules.get(package)
    try:
        has = _manifest(os.path.dirname(module.__file__))['version'] if module and module.__file__ else ""
    except (OSError, ValueError):
        has = ""
    if has == want and package in bpy.context.preferences.addons and hasattr(bpy.types.WindowManager, 'flow_api'):
        return ""
    return said or "The new version did not start"


def _clear(package):
    """Take what is left of a version that did not start out of Python, or the next one would be put together from both."""
    for name in [n for n in sys.modules if n == package or n.startswith(package + ".")]:
        del sys.modules[name]


def _on_disk(path, package):
    """Whether the files that Blender will load at its next start are those of that zip. If not, put them there."""
    _ext, repo, name = package.split(".")
    goal = os.path.join(next(r.directory for r in bpy.context.preferences.extensions.repos if r.module == repo), name)
    try:
        if _manifest(goal)['version'] == _version_in(path):
            return
    except (OSError, ValueError, KeyError):
        pass
    shutil.rmtree(goal, ignore_errors=True)
    with zipfile.ZipFile(path) as pack:
        pack.extractall(goal)


TRIAL = """
import bpy, sys
path, name = sys.argv[-2:]
bpy.ops.extensions.package_install_files(filepath=path, repo='user_default', enable_on_install=True)
api = bpy.types.WindowManager.flow_api
bpy.ops.flow_sim.example(kind='ELECTRICITY')
assert api.read()['parts']
bpy.ops.preferences.addon_disable(module='bl_ext.user_default.' + name)
print('SIMBLEND STARTS')
"""


def try_out(path, blender, seconds=120):
    """Start a version in a hidden Blender with settings of its own. Returns why it failed, or an empty text. No bpy, for a thread."""
    if not blender or not os.path.isfile(blender):
        return ""
    with tempfile.TemporaryDirectory(prefix="simblend_try_", ignore_cleanup_errors=True) as home:
        script = os.path.join(home, "trial.py")
        with open(script, "w", encoding="utf-8") as file:
            file.write(TRIAL)
        env = {**os.environ, 'BLENDER_USER_RESOURCES': home}
        try:
            done = subprocess.run([blender, "--background", "--factory-startup", "--offline-mode", "--python", script, "--", path, OWN['id']], env=env, timeout=seconds,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            return "It took too long to start in a test"
        except OSError as err:
            print("SimBlend could not try the new version first:", err)
            return ""
    if "SIMBLEND STARTS" in done.stdout:
        return ""
    print(done.stdout[-4000:])
    lines = [t for t in done.stdout.splitlines() if re.match(r"(\w+Error|Error|RuntimeError)\b", t.strip())]
    return "It did not start in a test" + (f" ({lines[-1].strip()[:160]})" if lines else "")


def _version_in(path):
    with zipfile.ZipFile(path) as pack:
        return tomllib.loads(pack.read("blender_manifest.toml").decode())['version']


def _tell(title, lines, bad):
    print(f"SimBlend: {title}. " + " ".join(lines))
    if bpy.app.background:
        return

    def draw(self, _context):
        for line in lines:
            self.layout.label(text=line)
    bpy.context.window_manager.popup_menu(draw, title=title, icon='ERROR' if bad else 'CHECKMARK')


def swap(path, skip=""):
    """Replace this version by the one in a zip, and put this one back if that fails. Returns (what is in the zip, why it failed or an empty text).

    Blender takes this module apart meanwhile, so it runs from a timer and never from a button, whose class would vanish under it.
    """
    package, repo, row = __package__, _repo().module, None
    try:
        row = check(path)
        old = _pack()
        own = bpy.context.preferences
        if own.use_preferences_save and own.is_dirty:
            bpy.ops.wm.save_userpref()
        kept = keep(own.addons[package].preferences)
        kept[KEY]['skip'] = skip
        said = _install(path, repo)
        lost = False
        if said:
            _clear(package)
            lost = bool(_install(old, repo))
            _on_disk(old, package)
        entry = own.addons.get(package)
        if lost:
            own.use_preferences_save = False        # the saved ones still have everything, and are read at the next start
            raise UpdateError(f"{said}. SimBlend {OWN['version']} is back and starts when you restart Blender. Save your file and restart now")
        give(entry.preferences, kept)
        own.is_dirty = True
        if said:
            raise UpdateError(f"{said}. SimBlend {OWN['version']} is back, with your settings. Restart Blender before you go on")
        for name in os.listdir(os.path.dirname(old)):       # only the last one is kept
            if name != os.path.basename(old):
                os.remove(os.path.join(os.path.dirname(old), name))
        return row, ""
    except (UpdateError, OSError) as err:
        return row, str(err)


def begin(path, skip=""):
    """Try it out and then install it, outside of any button."""
    if _now['busy']:
        return
    from . import extend_view
    spots = [a.as_pointer() for _w, a in extend_view.places()]
    window, blender, told = bpy.context.window, bpy.app.binary_path, {}
    work = tempfile.mkdtemp(prefix="simblend_")
    mine = os.path.join(work, "simblend.zip")       # so that it can't change between the check and the installation

    def test():
        try:
            shutil.copyfile(path, mine)
            check(mine, version)
            told['fault'] = try_out(mine, blender)
        except (UpdateError, OSError) as err:
            told['fault'] = str(err)
        except Exception as err:        # noqa: BLE001  the page must not wait for ever
            told['fault'] = f"{type(err).__name__}: {err}"

    def run():
        if 'fault' not in told:
            return 0.2
        fault, row = told['fault'], None
        if fault:
            fault += f". Nothing was changed, and SimBlend {OWN['version']} goes on"
        else:
            shown = next((w for w in bpy.context.window_manager.windows if w == window), bpy.context.window_manager.windows[0])
            with bpy.context.temp_override(window=shown):
                if shown.screen.is_animation_playing:
                    bpy.ops.screen.animation_cancel(restore_frame=False)
                row, fault = swap(mine, skip)
        shutil.rmtree(work, ignore_errors=True)
        _now['busy'] = False
        if fault:
            _now['fault'] = fault
            redraw()
            _tell("The update did not work", [fault[k:k + 110] for k in range(0, len(fault), 110)], True)
            return None
        fresh = sys.modules.get(__package__ + ".updater")
        if hasattr(fresh, 'arrived'):
            fresh.arrived(OWN['version'], row['restart'], spots)
        return None
    version = tuple(bpy.app.version)
    _now['busy'] = True
    _now.pop('fault', None)
    threading.Thread(target=test, daemon=True).start()
    bpy.app.timers.register(run, first_interval=0.4, persistent=True)


def arrived(old, restart, spots):
    """The new version tells that it is there. Called by the old one."""
    _now['came'] = old, restart
    text = f"SimBlend is now {OWN['version']}, after {old}"
    if restart:
        text += ". Restart Blender to finish"

    def show():
        from . import extend_view
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.as_pointer() in spots and area.type == 'NODE_EDITOR':
                    with bpy.context.temp_override(window=window, area=area):
                        extend_view.show(bpy.context, KEY, area)
                    extend_view.say(text, restart)
        return None
    print(text)
    if not bpy.app.background:
        bpy.app.timers.register(show, first_interval=0.5)


# ---- the page

_past = {'all': None, 'open': None, 'whole': False}


def past():
    """The version history that comes with this SimBlend, so it needs no internet."""
    if _past['all'] is None:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "NEWS.md"), encoding="utf-8") as file:
                _past['all'] = history(file.read())
        except (OSError, UnicodeDecodeError):
            _past['all'] = []
        _past['open'] = {OWN['version']}
    return _past['all']


def fold(what):
    """A click in the version history: a version opens or closes, None shows all of them or only the latest."""
    past()
    if what is None:
        _past['whole'] = not _past['whole']
    else:
        _past['open'] ^= {what}


def _told_day(date):
    """2026-12-30 as Dec 30, 2026."""
    try:
        year, month, day = map(int, date.split("-"))
        return f"{('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')[month - 1]} {day}, {year}"
    except (ValueError, IndexError):
        return date


def _history():
    some = past()
    shown = some if _past['whole'] else some[:FEW]
    out = [('STAGE', version, _told_day(date), head, told if version in _past['open'] else None, "YOU HAVE THIS" if version == OWN['version'] else "", ('NEWS', version), row is shown[-1])
           for row in shown for version, date, head, told in (row,)]
    if len(some) > FEW:
        out.append(('ACT', [("Show Only the Latest" if _past['whole'] else f"Show All {len(some)} Versions", 'BACK' if _past['whole'] else 'BOOK', 'NEWS', None)]))
    return [('TITLE', "Version History"), *(out or [('TEXT', "The file NEWS.md is missing.")])]


def row():
    """What the Sim Config tab shows as the title of the page."""
    new = found()
    return {'id': KEY, 'name': "Updates", 'version': OWN['version'], 'line': f"SimBlend {new['version']} is ready to install" if new else f"You have SimBlend {OWN['version']}",
            'about': "", 'author': "", 'icon': 'UPDATE', 'own': False, 'state': 'READY' if new else 'NEWEST'}


class FlowUpdateSettings(bpy.types.PropertyGroup):
    online: bpy.props.BoolProperty(name="Look on GitHub", default=True, update=_again,
                                   description="Look for a newer version once an hour, and get it. Nothing about you or your file is sent")
    repo: bpy.props.StringProperty(name="Repository", default="LandonSiler/simblend", update=_again, description="Where SimBlend is on GitHub, as owner/name")
    token: bpy.props.StringProperty(name="Access Token", subtype='PASSWORD', update=_again,
                                    description="Only needed for a private repository when Git is not signed in on this computer. Make a fine-grained token that can only read "
                                    "this repository. It is saved with Blender's preferences on this computer, never in a .blend file")
    watch: bpy.props.BoolProperty(name="Look for New Versions", default=True, update=redraw,
                                  description="Look on GitHub and in the folders below, and show a button when a newer SimBlend is there. Nothing is installed before you press it")
    downloads: bpy.props.BoolProperty(name="Look in Downloads", default=True, update=lambda _s, _c: look(), description="Look in the Downloads folder")
    folder: bpy.props.StringProperty(name="Another Folder", subtype='DIR_PATH', update=lambda _s, _c: look(),
                                     description="Another folder in which new versions arrive")
    skip: bpy.props.StringProperty(options={'HIDDEN'})

    def page(self):
        why, new, came, back = managed(), found(), _now.get('came'), previous()
        if why:
            return [('TITLE', "Updates"), ('TEXT', why), *_history()]
        out = [('TITLE', "New Version")]
        if 'fault' in _now and not _now['busy']:
            out.append(('WARN', "The last update did not work. " + _now['fault'] + "."))
        if came:
            out.append(('GOOD', f"SimBlend is now {OWN['version']}, after {came[0]}."))
            if came[1]:
                out.append(('WARN', "Restart Blender to finish this update."))
        if _now['busy']:
            out.append(('TEXT', "Trying the new version in a hidden Blender first. After that it is installed, and SimBlend is gone for a moment."))
        elif new:
            out += [('GOOD', f"SimBlend {new['version']} is here. You have {OWN['version']}."), *([('TEXT', f"It comes from GitHub, {new['from']}, and all its files are complete.")] if 'from' in new else
                       [('TEXT', new['path']), ('TEXT', "Install it only if you know where this file came from.")])]
            if new['restart']:
                out.append(('TEXT', "Blender has to be restarted after this one."))
            if bpy.data.is_dirty:
                out += [('WARN', "Your file has changes that are not saved."),
                        ('BUTTON', "Save and Update", "flow_sim.update", {'way': 'SAVE'}, ""), ('BUTTON', "Update Without Saving", "flow_sim.update", {'way': 'PLAIN'}, "")]
            else:
                out.append(('BUTTON', f"Update to {new['version']}", "flow_sim.update", {'way': 'PLAIN'}, ""))
            if self.skip != new['version']:
                out.append(('BUTTON', "Skip This Version", "flow_sim.update", {'way': 'SKIP'}, "The notice stays away until a newer one comes"))
        else:
            out.append(('TEXT', "Looking" if looking() or fetching() else "There is no newer version."))
            if _now['odd']:
                out.append(('WARN', _now['odd']))
        if not _now['busy']:
            out.append(('BUTTON', "Look Now", "flow_sim.update", {'way': 'LOOK'}, ""))
        if new and new['news']:
            out += [('TITLE', "What Is New")] + [('TEXT', t) for t in new['news']]
        out += _history()
        out += [('TITLE', "GitHub"), ('SET', "online")]
        if self.online:
            fault = _now['fault_web']
            if not bpy.app.online_access:
                out.append(('WARN', "Blender does not allow add-ons to use the internet. Turn on Allow Online Access in its preferences, under System."))
            elif fetching():
                out.append(('TEXT', "Looking on GitHub"))
            elif fault:
                out.append(('WARN', fault[0] + "."))
                if fault[1] and not self.token and _now['git']:
                    out += [('TEXT', "Sign in once with your GitHub account in the window that Git opens. Git keeps the sign-in, and SimBlend never sees it."),
                            ('BUTTON', "Sign In to GitHub", "flow_sim.update", {'way': 'SIGN'}, "")]
            elif _now['last']:
                out.append(('GOOD', "SimBlend can read the repository."))
            out += [('SET', "repo"), ('SET', "token")]
        out += [('TITLE', "Where to Look"), ('SET', "watch"), ('SET', "downloads"), ('SET', "folder")]
        if back and not _now['busy']:
            out += [('TITLE', "Previous Version"), ('TEXT', f"SimBlend {back[1]} was kept when you updated. Going back keeps your settings. Files that you saved since may need the newer version."),
                    ('BUTTON', f"Go Back to {back[1]}", "flow_sim.update", {'way': 'BACK'}, "")]
        return out


class FLOW_OT_update(bpy.types.Operator):
    bl_idname = "flow_sim.update"
    bl_label = "Update SimBlend"
    bl_description = "Install the newer SimBlend that was found"
    bl_options = {'INTERNAL'}
    way: bpy.props.EnumProperty(items=[(k, k.title(), "") for k in ('PLAIN', 'SAVE', 'SKIP', 'LOOK', 'BACK', 'SIGN')], options={'SKIP_SAVE'})

    def execute(self, _context):
        new, own = found(), settings()
        if self.way == 'LOOK':
            _seen.clear()
            look()
            fetch()
            return {'FINISHED'}
        if self.way == 'SIGN':
            fetch(ask=True)
            return {'FINISHED'}
        if managed():
            self.report({'ERROR'}, managed())
            return {'CANCELLED'}
        if self.way == 'BACK':
            back = previous()
            if back is None:
                return {'CANCELLED'}
            if bpy.data.is_dirty:
                self.report({'ERROR'}, "Save your file first")
                return {'CANCELLED'}
            begin(back[0], skip=OWN['version'])     # or the notice would offer this one again at once
            return {'FINISHED'}
        if new is None or self.way != 'SKIP' and not os.path.isfile(new['path']):
            look()
            self.report({'ERROR'}, "The file is not there any more")
            return {'CANCELLED'}
        if self.way == 'SKIP':
            own.skip = new['version']
            redraw()
            return {'FINISHED'}
        if self.way == 'SAVE':
            if not bpy.data.filepath:
                bpy.ops.wm.save_as_mainfile('INVOKE_DEFAULT')
                return {'CANCELLED'}        # then the page offers the update without this question
            if 'FINISHED' not in bpy.ops.wm.save_mainfile():
                return {'CANCELLED'}
        begin(new['path'])
        return {'FINISHED'}


CLASSES = (FlowUpdateSettings, FLOW_OT_update)


def start():
    _now['looked'] = time.monotonic() - EVERY + 4       # not while Blender still starts
    _now['asked'] = time.monotonic() - ONLINE + 8
    _now['git'] = github.git() is not None
    if not bpy.app.background:
        bpy.app.timers.register(_watch, first_interval=2.0, persistent=True)


def stop():
    if bpy.app.timers.is_registered(_watch):
        bpy.app.timers.unregister(_watch)
