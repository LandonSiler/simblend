# SPDX-License-Identifier: GPL-3.0-or-later
"""What new files begin with: the looks of labels, fluid and electricity that the user has set as default. Existing files keep theirs."""
import json
import os

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty

from . import look, model, styles, tags

KINDS = {'LABELS': "labels", 'FLUID': "the fluid", 'ELECTRIC': "electricity"}
# Settings of the scene that are on the same page, and so belong to the same default
WITH = {'LABELS': ("show_labels", "see_through", "show_field", "show_particles", "show_ground", "charge_bar", "charge_text", "charge_model"),
        'FLUID': ("fluid_color",), 'ELECTRIC': ("electric_color", "real_lights", "light_size", "light_gain", "light_shadows")}
_cache = {'stamp': None, 'data': {}}


def _path(create=False):
    return os.path.join(os.path.dirname(styles._path('FLUID', create)), "defaults.json")


def chosen():
    """{kind: its settings} of what the user has set as default."""
    try:
        stamp = os.path.getmtime(_path())
    except OSError:
        return {}
    if _cache['stamp'] != stamp:
        try:
            with open(_path(), encoding='utf-8') as file:
                data = json.load(file)
            data = {k: v for k, v in data.items() if k in KINDS and isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):       # a file that was changed by hand
            data = {}
        _cache.update(stamp=stamp, data=data)
    return _cache['data']


def _write(data):
    with open(_path(True), 'w', encoding='utf-8') as file:
        json.dump(data, file, indent=2)
    _cache['stamp'] = None


def _own(net, kind):
    return net.tags if kind == 'LABELS' else net.power_look if kind == 'ELECTRIC' else net.look


def now(net, kind):
    """The settings as they are in this file."""
    own = _own(net, kind)
    return {'style': own.style, 'settings': tags.values(own) if kind == 'LABELS' else look.values(own), 'scene': {key: getattr(net, key) for key in WITH[kind]}}


def built_in(net, kind):
    """The same as SimBlend comes with it."""
    own = _own(net, kind)
    style = own.bl_rna.properties['style'].default
    settings = tags.PRESETS[style] if kind == 'LABELS' else look.READY[kind].get(style, {})
    return {'style': style, 'settings': settings, 'scene': {key: net.bl_rna.properties[key].default for key in WITH[kind]}}


def is_default(net, kind, want=None):
    """Whether this file looks as new files will, or as want says."""
    want, own = want or chosen().get(kind) or built_in(net, kind), _own(net, kind)
    if (tags if kind == 'LABELS' else look).differs(own, want.get('settings', {})):
        return False
    return own.style == want.get('style') and all(getattr(net, key) == value for key, value in want.get('scene', {}).items() if key in WITH[kind])


def use(net, kind, want=None):
    """Give this file the default look."""
    want, own = want or chosen().get(kind) or built_in(net, kind), _own(net, kind)
    if kind == 'LABELS':
        for key, usual in tags.DEFAULTS.items():
            try:
                setattr(own, key, want.get('settings', {}).get(key, usual))
            except (TypeError, ValueError):
                setattr(own, key, usual)
    else:
        look.assign(own, want.get('settings', {}))
    own.style = str(want.get('style', own.style))
    for key, value in want.get('scene', {}).items():
        if key in WITH[kind]:
            try:
                setattr(net, key, value)
            except (TypeError, ValueError):
                pass


def dress(scene, new=False):
    """Give a scene that has nothing of SimBlend yet the user's defaults, once. What was changed in an older file by hand stays, unless it is new."""
    net = scene.flow_net
    if net.dressed:
        return
    net.dressed = True
    if not model.parts_in(scene) and not net.electric_field and not net.fluid_field:
        for kind in chosen():
            if new or is_default(net, kind, built_in(net, kind)):
                use(net, kind)


@persistent
def _on_load(*_):
    for scene in bpy.data.scenes:
        new = not bpy.data.filepath and not model.parts_in(scene)
        if new:         # the startup file may have been dressed before, with another default
            scene.flow_net.dressed = False
        dress(scene, new)


class FLOW_OT_default(bpy.types.Operator):
    bl_idname = "flow_sim.default"
    bl_label = "Default Look"
    bl_options = {'REGISTER', 'UNDO'}
    kind: EnumProperty(name="Of", items=[(k, name.capitalize(), "") for k, name in KINDS.items()], options={'SKIP_SAVE'})
    action: EnumProperty(name="Action", options={'SKIP_SAVE'}, items=(
        ('SET', "Set as Default", "New files begin with the look that this file has now. Existing files keep theirs"),
        ('USE', "Use the Default", "Give this file the look that new files begin with"),
        ('FORGET', "Back to the Original Default", "New files begin with the look that SimBlend comes with")))

    @classmethod
    def description(cls, _context, props):
        return cls.bl_rna.properties['action'].enum_items[props.action].description if props.action else ""

    def execute(self, context):
        net, data = context.scene.flow_net, dict(chosen())
        try:
            if self.action == 'SET':
                _write({**data, self.kind: now(net, self.kind)})
            elif self.action == 'FORGET':
                data.pop(self.kind, None)
                _write(data)
            else:
                use(net, self.kind)
        except OSError as err:
            self.report({'ERROR'}, f"The default can't be saved: {err}")
            return {'CANCELLED'}
        return {'FINISHED'}


CLASSES = (FLOW_OT_default,)


def start():
    bpy.app.handlers.load_post.append(_on_load)


def stop():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
