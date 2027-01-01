# SPDX-License-Identifier: GPL-3.0-or-later
"""Which theme the views have: one of ours, one that follows Blender, or a file of the user."""
import os

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import theme

WATCH = 1.5             # seconds between looks at Blender's theme while it is followed
_kept = {}              # {key: theme} of the files


def _prefs():
    found = bpy.context.preferences.addons.get(__package__)
    return found.preferences if found else None


def folder(make=False):
    try:
        return bpy.utils.extension_path_user(__package__, path="themes", create=make)
    except ValueError:          # not installed as an extension
        return bpy.utils.user_resource('CONFIG', path="simblend_themes", create=make)


def _of_blender():
    look = bpy.context.preferences.themes[0]

    def find(places, *names):
        at = look if places[0] in {'properties', 'node_editor'} else look.user_interface
        for place in places:
            at = getattr(at, place, None)
        for name in names:
            value = getattr(at, name, None)
            if value is not None:
                return tuple(float(x) for x in value[:3])
        return None
    return theme.finish({'name': "Follow Blender", 'about': "The colors of your Blender theme", **theme.from_blender(find)})


def files():
    """{key: theme} of the user's own ones."""
    where, out = folder(), {}
    for name in sorted(os.listdir(where)) if where and os.path.isdir(where) else ():
        path = os.path.join(where, name)
        if name.endswith(".json"):
            try:
                key = 'FILE:' + name, os.path.getmtime(path)
                if key not in _kept:
                    _kept[key] = theme.load(path)
                out[key[0]] = _kept[key]
            except (OSError, theme.ThemeError):
                continue
    return out


def every():
    """{key: theme}, ours first."""
    out = dict(theme.BUILT)
    try:
        out[theme.FOLLOW] = _of_blender()
    except theme.ThemeError:
        pass
    return {**out, **files()}


def chosen():
    own = _prefs()
    return own.theme if own else 'HOLOGRAM'


def apply(_self=None, _context=None):
    """Paint the views in what is chosen now."""
    found = every().get(chosen(), theme.FIRST)
    if found != theme.now['paint'].theme:
        theme.now['paint'] = theme.NONE if found is theme.FIRST else theme.Paint(found)
        redraw()
    follow = chosen() == theme.FOLLOW and not bpy.app.background
    if follow and not bpy.app.timers.is_registered(_follow):
        bpy.app.timers.register(_follow, first_interval=WATCH)


def choose(key):
    own = _prefs()
    if own is None or key not in every():
        raise theme.ThemeError("There is no such theme")
    own.theme = key


def _follow():
    if chosen() != theme.FOLLOW:
        return None
    try:
        found = _of_blender()
    except theme.ThemeError:
        return WATCH
    if found != theme.now['paint'].theme:
        theme.now['paint'] = theme.Paint(found)
        redraw()
    return WATCH


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'NODE_EDITOR':
                area.tag_redraw()


def add(path):
    """Keep a theme from a file. Returns its key."""
    found = theme.load(path)
    name = "".join(c if c.isalnum() else "_" for c in found['name'].lower()).strip("_")[:40] or "theme"
    where = folder(True)
    with open(os.path.join(where, name + ".json"), 'w', encoding='utf-8') as file:
        file.write(theme.text_of(found))
    return f"FILE:{name}.json"


class FLOW_OT_theme(bpy.types.Operator):
    bl_idname = "flow_sim.theme"
    bl_label = "Theme"
    bl_description = "Paint the sim views in these colors"
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'HIDDEN'})

    def execute(self, _context):
        try:
            choose(self.key)
        except theme.ThemeError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_theme_load(bpy.types.Operator, ImportHelper):
    bl_idname = "flow_sim.theme_load"
    bl_label = "Load Theme"
    bl_description = "Take a theme from a .json file, or the colors of a Blender theme (.xml)"
    filter_glob: StringProperty(default="*.json;*.xml", options={'HIDDEN'})

    def execute(self, _context):
        try:
            choose(add(self.filepath))
        except (theme.ThemeError, OSError) as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_theme_save(bpy.types.Operator, ExportHelper):
    bl_idname = "flow_sim.theme_save"
    bl_label = "Save Theme"
    bl_description = "Write the theme in use to a .json file. Change its colors in any text editor and load it again to have your own"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})

    def invoke(self, context, event):
        self.filepath = theme.now['paint'].theme['name'].lower().replace(" ", "_") + ".json"
        return ExportHelper.invoke(self, context, event)

    def execute(self, _context):
        try:
            with open(self.filepath, 'w', encoding='utf-8') as file:
                file.write(theme.text_of(theme.now['paint'].theme))
        except OSError as err:
            self.report({'ERROR'}, f"The file can't be written: {err.strerror}")
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_theme_remove(bpy.types.Operator):
    bl_idname = "flow_sim.theme_remove"
    bl_label = "Remove Theme"
    bl_description = "Take the theme in use out of the list. The file that it was loaded from stays"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, _context):
        return chosen().startswith('FILE:')

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, _context):
        name = os.path.basename(chosen().removeprefix('FILE:'))
        choose('HOLOGRAM')
        try:
            os.remove(os.path.join(folder(), name))
        except OSError:
            pass
        return {'FINISHED'}


CLASSES = (FLOW_OT_theme, FLOW_OT_theme_load, FLOW_OT_theme_save, FLOW_OT_theme_remove)


def _first():
    apply()


def start():
    if bpy.app.background:
        apply()
    else:
        bpy.app.timers.register(_first, first_interval=0.0)     # once the preferences are there


def stop():
    for timer in (_follow, _first):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
    theme.now['paint'] = theme.NONE
    _kept.clear()
