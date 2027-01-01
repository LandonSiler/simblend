# SPDX-License-Identifier: GPL-3.0-or-later
"""The Sim tab, next to Layout and Modeling."""
import os

import bpy
from bpy.app.handlers import persistent

from . import desk
from .pace import timed

NAME = "Sim"
READY = "flow_ready"
MOVED = "flow_desk"     # its node editor was turned to Sim Config, which is done once
DONE = "0.30"  # files from before had a Look page in the sidebar, so they are turned once more
FILE = os.path.join(os.path.dirname(__file__), "sim_workspace.blend")


def add(window, show=True):
    """Put the tab after Layout when the file does not have it, and go there if asked."""
    if NAME not in bpy.data.workspaces:
        with bpy.data.libraries.load(FILE, link=False) as (_there, wanted):
            wanted.workspaces = [NAME]
        for name in (NAME, "Layout"):
            tab = bpy.data.workspaces.get(name)
            if tab and "Layout" in bpy.data.workspaces:
                with bpy.context.temp_override(window=window, workspace=tab):
                    bpy.ops.workspace.reorder_to_front()
    if show:
        window.workspace = bpy.data.workspaces[NAME]


def _open(tab):
    """Whether something has to be set up in the tab."""
    return tab.get(READY) != DONE or not tab.get(MOVED) and not desk.inline()


def _open_sidebars():
    """The first time that the tab is shown, turn its sidebars to the add-on's own pages.

    Blender only accepts a page once the sidebar was drawn.
    """
    for window in bpy.context.window_manager.windows:
        tab = window.workspace
        if tab.name != NAME or not _open(tab):
            continue
        if not desk.inline() and not tab.get(MOVED) and not desk.framed(window):        # the views have windows of their own, so this is for the settings
            from . import guide
            for area in window.screen.areas:
                if area.type == 'NODE_EDITOR' and area.spaces.active.tree_type in guide.own() | {guide.nodes.TREE}:
                    guide.turn(area, desk.editor_of('CONFIG'))
            tab[MOVED] = 1
        if tab.get(READY) == DONE:
            continue
        done = True
        for area in window.screen.areas:
            page = {'VIEW_3D': "Sim", 'NODE_EDITOR': "Sim"}.get(area.type)
            for region in area.regions:
                if page and region.type == 'UI' and area.spaces.active.show_region_ui:
                    if region.width <= 1:  # not laid out yet
                        done = False
                        continue
                    try:  # done only when it stayed: the first drawing can still turn it back
                        if region.active_panel_category != page:
                            done = False
                            region.active_panel_category = page
                            area.tag_redraw()
                    except (AttributeError, TypeError):
                        done = False
                        area.tag_redraw()
        if done:
            tab[READY] = DONE
    return None


@timed("Workspace")
def _on_draw():
    tab = bpy.context.workspace
    if tab and tab.name == NAME and _open(tab) \
            and not bpy.app.timers.is_registered(_open_sidebars):
        bpy.app.timers.register(_open_sidebars, first_interval=0.2)


def _wanted():
    """New files and files with parts get the tab. Other files are left as they are."""
    prefs = bpy.context.preferences.addons.get(__package__)
    if prefs and not prefs.preferences.add_tab:
        return False
    return not bpy.data.filepath or any(
        o.type == 'MESH' and o.flow_part.role != 'NONE' for o in bpy.data.objects)


def _add_quietly():
    windows = bpy.context.window_manager.windows
    if windows and NAME not in bpy.data.workspaces and _wanted():
        add(windows[0], show=False)
    return None


@persistent
def _on_load(*_):
    if not bpy.app.background:
        bpy.app.timers.register(_add_quietly, first_interval=0.1)


class FLOW_OT_workspace(bpy.types.Operator):
    bl_idname = "flow_sim.workspace"
    bl_label = "Open Sim Workspace"
    bl_description = "Go to the Sim tab, with the 3D view and the node editor together"

    def execute(self, context):
        add(context.window)
        return {'FINISHED'}


_handle = None


def start():
    global _handle
    if not bpy.app.background:
        _handle = bpy.types.SpaceNodeEditor.draw_handler_add(_on_draw, (), 'WINDOW', 'POST_PIXEL')
    bpy.app.handlers.load_post.append(_on_load)
    _on_load()


def stop():
    global _handle
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    for timer in (_add_quietly, _open_sidebars):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
