# SPDX-License-Identifier: GPL-3.0-or-later
"""The time that SimBlend shows.

An endless live run has a clock of its own and draws itself (see flow_view.py), so Blender's timeline stands still meanwhile. In all other
cases, such as a result of Calculate or a run that follows the timeline, the time is that of the scene.
"""
import time

import bpy
from bpy.app.handlers import persistent

STEP = 1 / 60       # between two pictures, at the least

forced = None       # for tests: whether live runs draw themselves. Without a window they don't by themselves
_now = dict(at=0.0, top=0.0, last=None, scene=None, drawn=0.0)      # top: how far it has been
listeners = []      # called after every new frame, such as by the views that show values


def own(scene):
    """Whether the live run of a scene has its own clock."""
    net = scene.flow_net
    if forced is not None and not forced or forced is None and bpy.app.background:
        return False
    return net.live and net.run_length == 'ENDLESS' and net.live_direct and not any(
        obj and not obj.get('flow_live') for obj in (net.electric_field, net.fluid_field))


def _mine(scene):
    if _now['scene'] != scene.name:
        _now.update(scene=scene.name, at=0.0, top=0.0, last=None)
    return _now


def exact(scene):
    """The frame that shows, with the part of the next one that has passed."""
    return scene.flow_net.frame_start + _mine(scene)['at'] if own(scene) else scene.frame_current_final


def frame(scene):
    """The frame that shows, in the count of the timeline."""
    return scene.flow_net.frame_start + int(_mine(scene)['at']) if own(scene) else scene.frame_current


def go(scene, at):
    """Jump to a frame."""
    if own(scene):
        mine = _mine(scene)
        mine['at'] = mine['top'] = max(float(at - scene.flow_net.frame_start), 0.0)
    else:
        scene.frame_set(at)


def runs():
    """Whether the own clock runs."""
    return _now['last'] is not None


def _rolls():
    """Whether the timeline plays."""
    return any(w.screen.is_animation_playing for w in bpy.context.window_manager.windows if w.screen)


def playing():
    scene = bpy.context.scene
    return runs() if scene is not None and own(scene) else _rolls()


def start():
    if not runs():
        _now['last'] = time.perf_counter()
        if not bpy.app.timers.is_registered(beat) and not bpy.app.background:
            bpy.app.timers.register(beat, first_interval=0.0, persistent=True)


def stop():
    if runs():
        _now['last'] = None
        redraw(True)


def toggle():
    stop() if runs() else start()


def advance(scene, ready):
    """Move on by the time that has passed, but not past the frames that have been worked out. Returns whether anything changed."""
    now, mine = time.perf_counter(), _mine(scene)
    if mine['last'] is None:
        return False
    passed = min(now - mine['last'], 0.2)        # after a pause of the window it goes on from where it was
    mine['last'], before = now, mine['at']
    mine['at'] = mine['top'] = max(min(before + passed * _fps(scene), ready - 0.001), before)
    return mine['at'] != before


def _fps(scene):
    return scene.render.fps / scene.render.fps_base


def back(net):
    """Seconds between the moment that shows and the last one that was reached."""
    mine = _mine(net.id_data)
    return (mine['top'] - mine['at']) / _fps(net.id_data)


def set_back(net, seconds):
    mine = _mine(net.id_data)
    _now['last'] = None
    mine['at'] = max(mine['top'] - seconds * _fps(net.id_data), 0.0)
    redraw(True)


def reset():
    """Back to the start, without stopping."""
    _now.update(at=0.0, top=0.0)


def beat():
    """Shows one picture after the other."""
    from . import live
    began, scene = time.perf_counter(), bpy.context.scene
    if not runs():
        return None
    try:
        if scene is None or not own(scene) or bpy.app.is_job_running('RENDER'):
            if scene is None or not own(scene):
                _now['last'] = None
                return None
            return 0.25
        if live.beat(scene) and began - _now['drawn'] > 0.04 * _slow():
            _now['drawn'] = began
            for listener in listeners:
                listener(scene)
        redraw()
    except ReferenceError:      # something was deleted meanwhile
        return 0.1
    return STEP


def _slow():
    """Draw the views with values less often where each picture takes long."""
    gap, _now['gap'] = _now.get('gap', 0.0), time.perf_counter()
    each = _now['each'] = 0.9 * _now.get('each', STEP) + 0.1 * min(_now['gap'] - gap, 0.2)
    return 1.0 if each < 0.05 else 2.5


def redraw(all_=False):
    """Draw the 3D views again, or with all_ the other views too."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                for region in area.regions:
                    if region.type == 'WINDOW':
                        region.tag_redraw()
            elif all_ and area.type == 'NODE_EDITOR':
                area.tag_redraw()


class FLOW_OT_play(bpy.types.Operator):
    bl_idname = "flow_sim.play"
    bl_label = "Play or Pause"
    bl_description = "Let the simulation run, or stop it where it is"

    key: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'}, description="Whether the space bar was pressed")

    def invoke(self, context, _event):
        if self.key and (not own(context.scene) or _other(context)):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        if own(context.scene):
            toggle()
        elif not bpy.app.background:
            from . import desk
            desk.roll()
        return {'FINISHED'}


def _other(context):
    """Whether the space bar does something else in the keymap of the user."""
    keys = context.window_manager.keyconfigs.active
    return getattr(keys.preferences, 'spacebar_action', 'PLAY') != 'PLAY'


@persistent
def _on_play(scene, *_):
    """The Play button of the timeline starts the simulation too, as it always did."""
    if not own(scene) or bpy.app.background:
        return

    bpy.app.timers.register(take_over, first_interval=0.0)


def take_over():
    """Stop the timeline, and start or stop the simulation in its place."""
    if _rolls():
        window = next(w for w in bpy.context.window_manager.windows if w.screen.is_animation_playing)
        with bpy.context.temp_override(window=window, screen=window.screen):
            bpy.ops.screen.animation_cancel(restore_frame=True)
        toggle()


@persistent
def _on_load(*_):
    _now.update(at=0.0, top=0.0, last=None, scene=None)


_keys = []


def register():
    bpy.utils.register_class(FLOW_OT_play)
    bpy.app.handlers.animation_playback_pre.append(_on_play)
    bpy.app.handlers.load_post.append(_on_load)
    config = bpy.context.window_manager.keyconfigs.addon
    if config:
        keys = config.keymaps.new(name="Frames")
        item = keys.keymap_items.new("flow_sim.play", 'SPACE', 'PRESS')
        item.properties.key = True
        _keys.append((keys, item))


def unregister():
    _now['last'] = None
    if bpy.app.timers.is_registered(beat):
        bpy.app.timers.unregister(beat)
    for keys, item in _keys:
        keys.keymap_items.remove(item)
    _keys.clear()
    for rows, func in ((bpy.app.handlers.animation_playback_pre, _on_play), (bpy.app.handlers.load_post, _on_load)):
        if func in rows:
            rows.remove(func)
    bpy.utils.unregister_class(FLOW_OT_play)
