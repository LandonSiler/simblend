# SPDX-License-Identifier: GPL-3.0-or-later
"""Flow Assistant: an AI that builds, checks and explains what is in Flow Network, from a chat or from an app of its own."""
import json
import os
import sys

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import bubble, claude, outside, tools
from .chat import talk

PATIENCE = 20       # seconds that an outside app waits for the user before it is told to ask again
_state = {'core': None, 'mark': None, 'fault': ""}


def prefs():
    entry = bpy.context.preferences.addons.get(__package__)
    return entry.preferences if entry else None


def folder():
    return bpy.utils.extension_path_user(__package__, path="", create=True)


def python():
    """The Python that comes with Blender. sys.executable is Blender itself."""
    if os.path.basename(sys.executable or "").lower().startswith("python"):
        return sys.executable
    place = os.path.join(sys.prefix, "bin")
    names = ["python.exe"] if sys.platform == "win32" else [f"python{sys.version_info[0]}.{sys.version_info[1]}", "python3", "python"]
    return next((p for p in (os.path.join(place, n) for n in names) if os.path.isfile(p)), None)


def command():
    """How an outside app starts the bridge."""
    return [python() or "python", "-s", "-E", "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_bridge.py"), folder()]


# ---- apps outside of Blender

def _answer(name, values):
    """Called in a thread for each request."""
    job = tools.submit(tools.Job(name, values, 'OUTSIDE', PATIENCE))
    if not job.done.wait(590):
        tools.cancel(job)
        return "Blender did not get to it in time. It may be busy", True
    return job.text, job.bad


def _heard(job):
    if job.short and not (job.name in {'describe', 'read', 'validate'}):
        talk.add('DO', f"Outside app: {job.short}", bad=job.bad)
    if job.name in tools.CHANGES and not job.bad:
        talk.remark("Another assistant has changed the scene since your last answer.")


def _asked(card):
    talk.add('CARD', "", card=card)


def _switch(self=None, _context=None):
    own = self or prefs()
    outside.stop()
    _state['fault'] = ""
    if own and own.outside:
        try:
            outside.start(folder(), _answer)
        except OSError as err:
            _state['fault'] = f"It could not be opened: {err}"


# ---- settings

class FlowAIPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    key: StringProperty(name="API Key", subtype='PASSWORD', update=lambda self, _c: bubble.redraw(),
                        description="Of your own Anthropic account. It is saved with Blender's preferences on this computer, never in a .blend file")
    model: EnumProperty(name="Model", items=claude.MODELS, default='claude-opus-5-6')
    effort: EnumProperty(name="Care", default='medium', items=(
        ('low', "Quick", "Answers sooner and costs less"), ('medium', "Normal", "Good for most work"), ('high', "Thorough", "Thinks longer, for hard circuits")))
    bubble: BoolProperty(name="Show the Chat Bubble", default=True, update=lambda _s, _c: bubble.redraw())
    where: EnumProperty(name="Where", default='SIM', update=lambda _s, _c: bubble.redraw(), items=(
        ('SIM', "Sim Tab Only", ""), ('ALL', "All Workspaces", "")))
    outside: BoolProperty(name="Allow AI Apps on This Computer", default=False, update=_switch,
                          description="Lets apps such as Claude Desktop or Claude Code build and check circuits here. Programs still wait for your click")

    def secret(self):
        return self.key.strip() or os.environ.get("ANTHROPIC_API_KEY", "").strip()

    def usable(self):
        return bool(self.secret()) and bpy.app.online_access

    def draw(self, _context):
        layout = self.layout
        if tools.api() is None:
            layout.label(text="Turn on the Flow Network add-on too. This one works on top of it", icon='ERROR')
        box = layout.box()
        box.label(text="Chat in Blender", icon='OUTLINER_OB_FONT')
        if not bpy.app.online_access:
            box.label(text="Allow Online Access is off in the System tab, so the chat can't work", icon='ERROR')
        row = box.row(align=True)
        row.prop(self, "key")
        row.operator("wm.url_open", text="", icon='URL').url = "https://platform.claude.com/settings/keys"
        if not self.key.strip() and os.environ.get("ANTHROPIC_API_KEY"):
            box.label(text="Uses the key from ANTHROPIC_API_KEY", icon='CHECKMARK')
        box.prop(self, "model")
        box.row().prop(self, "effort", expand=True)
        row = box.row()
        row.prop(self, "bubble")
        row.prop(self, "where", text="")
        col = box.column(align=True)
        col.scale_y = 0.85
        col.label(text="Your messages and a description of the parts in the scene go to Anthropic, and use is billed to your account there.")
        if self.model in {'claude-opus-5-6', 'claude-fable-5-2'}:
            col.label(text="Anthropic keeps what is sent to this model for 30 days.")
        box = layout.box()
        box.label(text="AI Apps Outside of Blender", icon='LINKED')
        box.prop(self, "outside")
        if _state['fault']:
            box.label(text=_state['fault'], icon='ERROR')
        col = box.column(align=True)
        col.scale_y = 0.85
        col.label(text="Claude Desktop: open Settings, Developer, Edit Config, paste the setup there, and restart it.")
        col.label(text="Claude Code: paste the command into a terminal.")
        row = box.row()
        row.operator("flow_ai.setup", text="Copy Setup for Claude Desktop", icon='COPYDOWN').app = 'DESKTOP'
        row.operator("flow_ai.setup", text="Copy Command for Claude Code", icon='COPYDOWN').app = 'CODE'


class FLOWA_OT_setup(bpy.types.Operator):
    bl_idname = "flow_ai.setup"
    bl_label = "Copy Setup"
    bl_description = "Copy what the other app needs to find Blender"
    bl_options = {'INTERNAL'}
    app: EnumProperty(items=(('DESKTOP', "Desktop", ""), ('CODE', "Code", "")))

    def execute(self, context):
        program, *rest = command()
        if self.app == 'DESKTOP':
            text = json.dumps({'mcpServers': {'flow-network': {'command': program, 'args': rest}}}, indent=2)
        else:
            text = "claude mcp add flow-network -- " + " ".join(f'"{part}"' if " " in part or "\\" in part else part for part in (program, *rest))
        context.window_manager.clipboard = text
        self.report({'INFO'}, "Copied")
        return {'FINISHED'}


# ---- the timer

def _tick():
    try:
        core = tools.api()
        if core is not _state['core']:      # Flow Network was turned on or off
            _state['core'] = core
            bubble.attach() if core else bubble.detach()
            bubble.redraw()
        busy = tools.step() if bpy.context.scene else False
        mark = talk.change, talk.busy, tuple(c['state'] for c in tools.cards)
        if mark != _state['mark'] or talk.busy:
            _state['mark'] = mark
            bubble.redraw()
        return 0.1 if busy or talk.busy or outside.running() else 0.3
    except (ReferenceError, AttributeError, RuntimeError) as err:
        print("Flow Assistant:", err)
        return 1.0


@persistent
def _on_load(*_):
    talk.remark("Another .blend file was opened since your last answer.")
    for card in tools.cards:
        if card['state'] == 'OPEN':
            card['state'] = 'OLD'


CLASSES = (FlowAIPreferences, FLOWA_OT_setup, *bubble.CLASSES)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    _state.update(core=None, mark=None)
    tools.heard.append(_heard)
    tools.asked.append(_asked)
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(_tick, first_interval=0.3, persistent=True)
    _switch()


def unregister():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    outside.stop()
    talk.stop()
    tools.clear()
    tools.heard.clear()
    tools.asked.clear()
    bubble.detach()
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
