# SPDX-License-Identifier: GPL-3.0-or-later
"""Slow motion: one PWM pulse or one AC wave, stretched over seconds.

The network stands still at one frame, and the timeline moves through a single cycle instead,
again and again. The cycle is worked out in tiny steps, as for the Waves of the oscilloscope.
"""
import math
import time

import bpy
import numpy as np
from bpy.types import Operator

from . import display, look, model, scope

STEPS = 240         # in the cycle
SETTLE = 3          # cycles that pass before it


def fps(scene):
    return scene.render.fps / scene.render.fps_base


def spot(scene):
    """The frame that stands still, counted from the start frame."""
    return max(scene.flow_net.slow_frame - scene.flow_net.frame_start, 0)


def place(scene):
    """(whole cycles so far, share of the current one) at the playhead."""
    turns = (scene.frame_current_final - scene.flow_net.slow_frame) / fps(scene) / scene.flow_net.slow_seconds
    return math.floor(turns), turns - math.floor(turns)


class Slow:
    """The cycle of a live run at one of its frames. It is read like the run itself."""

    def __init__(self, run, scene, i):
        self.run, self.scene, self.want = run, scene, key(run, scene, i)
        self.frame = run.start + run.base + i
        self.sim = sim = model.Simulation(bpy.context)
        sim.begin()
        sim.adopt(run.states[i])
        self.hertz, self.done, self.shown = 0.0, False, None
        self.work_ = scope.tracing(sim, 1, 0.1, STEPS, SETTLE, self._watch)

    def _watch(self, network, head, q, dt):
        sim = self.sim
        kept, sim.pulses = sim.pulses, []
        try:
            sim._save('ELECTRIC', network, head, q, dt)
        finally:
            sim.pulses = kept

    def work(self, seconds):
        """Go on working it out. Returns whether there is more to do."""
        if self.done:
            return False
        end = time.perf_counter() + (seconds or 1e9)
        old = self.run.setup.pose(self.frame) if self.run.setup.keyed else ()
        try:
            for found in self.work_:
                if found:
                    self.hertz = found[2]
                    self._finish()
                    return False
                if time.perf_counter() > end:
                    return True
        finally:
            from .live import _put_back
            _put_back(old)
        return False

    def _finish(self):
        self.done, sim = True, self.sim
        if not self.hertz:
            return
        rec = sim.record['ELECTRIC']
        self.rec = rec = {k: np.array(rec[k][:STEPS]) for k in ('head', 'q', 'table', 'level', 'state', 'energy')}
        rec['conc'] = rec['life'] = np.zeros((STEPS, 0))
        sim.record['ELECTRIC']['q'] = [rec['q'][0]]
        self.points = display.Points(sim, 'ELECTRIC')
        self.routes = display.Routes(sim, 'ELECTRIC', self.points.parts)
        push = self.routes.drive(rec['q'])
        self.top = float(push.max(initial=0))
        self.share, self.moved = self.routes.follow(rec['q'], self.top)
        self.rides = np.concatenate((np.zeros((1, self.moved.shape[1])), np.cumsum(self.moved, axis=0))) / STEPS
        self.brightest = display.largest(self.points.values(rec), sim.net)
        self.names = [part.obj.name for part in self.points.parts]
        self.volts, self.amps = {}, {}
        for k, part in enumerate(self.points.parts):
            if part.role in {'CAPACITOR', 'INDUCTOR'} and not part.off:
                self.volts[part.obj.name] = rec['table'][:, k, model.COLUMNS.index('across')]
                self.amps[part.obj.name] = rec['q'][:, part.main]

    @property
    def ready(self):
        return self.done and self.hertz > 0

    def step(self):
        return min(int(place(self.scene)[1] * STEPS), STEPS - 1)

    def show(self, again=False):
        """Put the moment at the playhead into the objects."""
        where = place(self.scene)
        if where == self.shown and not again:
            return
        run, net, i, points = self.run, self.scene.flow_net, self.step(), self.points
        rec = {key: rows[i:i + 1] for key, rows in self.rec.items()}
        if again:
            self.brightest = display.largest(points.values(self.rec), net)
        turns, at = where[0], where[1] * STEPS
        whole = int(at)
        ride = self.rides[whole] + (self.rides[whole + 1] - self.rides[whole]) * (at - whole) \
            + turns * self.rides[-1]
        ride = ride * fps(self.scene) * net.slow_seconds
        top = max(float(self.rec['table'][:, :, 1].max()), 1e-30)
        rows = look.table(points.parts, display.levels(self.sim, points.parts, rec), rec['table'],
                          self.share[i:i + 1], ride[None], self.moved[i:i + 1], top,
                          look.tracks(self.scene, points.parts, [self.frame]))
        run.put(net, 'ELECTRIC', points, points.values(rec), rows, self.brightest)
        self.shown = where

    # ---- what others read

    def span(self):
        return self.scene.frame_current, 1

    def tables(self, _domain):
        return self.rec['table'][[self.step()]], None, None

    @property
    def close_up(self):
        return self.run.close_up

    def swing(self, name):
        """(volts now, lowest, highest, amps going in) of a capacitor or coil, or None."""
        if name not in self.volts:
            return None
        volts, i = self.volts[name], self.step()
        return float(volts[i]), float(volts.min()), float(volts.max()), float(self.amps[name][i])

    def lines(self, name, role):
        """What a capacitor or a coil does at this moment, in words."""
        now = self.swing(name)
        if now is None:
            return None
        volts, low, high, amps = now
        most = float(np.abs(self.amps[name]).max())
        flow = display._scaled(abs(amps), "A")
        if role == 'INDUCTOR':
            return [f"{display._num(volts)} V across", f"{flow} flows on"]
        doing = "Rests" if abs(amps) < 0.01 * most else \
            f"Fills with {flow}" if amps * (volts or 1) > 0 else f"Gives back {flow}"
        return [f"{volts:.4g} V across", doing, f"from {low:.4g} to {high:.4g} V"]


def key(run, scene, i):
    return run.sim.serial, i, run.base, id(run.states[i]), scene.flow_net.scope.follow


def banner(scene):
    """What to write over the view while slow motion is on."""
    from . import live
    net = scene.flow_net
    if not net.slow:
        return ""
    if not net.live:
        return "Slow motion needs Live"
    now = live.slow_now()
    if now is None or not now.done:
        return "Slow motion: working it out"
    if not now.hertz:
        return "Nothing to slow down: this needs a PWM switch or alternating current"
    waves = any(p.hertz for p in now.points.parts) and (net.scope.follow == 'WAVES' or not any(
        p.role == 'PWM' and not p.off and 0 < p.share < 1 for p in now.points.parts))
    kind = "wave" if waves else "pulse"
    return f"Slow motion: one {kind} of {scope.seconds_text(1 / now.hertz)} takes {net.slow_seconds:.3g} s, " \
           f"{_round(net.slow_seconds * now.hertz):,} times slower"


def _round(x):
    size = 10 ** max(math.floor(math.log10(max(x, 1))) - 1, 0)
    return int(round(x / size) * size)


class FLOW_OT_slow(Operator):
    bl_idname = "flow_sim.slow"
    bl_label = "Slow Motion"
    bl_description = "Stop at this frame and stretch one PWM pulse or AC wave over seconds, to watch the current " \
                     "go into and out of capacitors. Press again to go back"

    def execute(self, context):
        scene, net = context.scene, context.scene.flow_net
        from .scope_view import release      # that module needs this one
        release(scene)
        if net.slow:
            net.slow = False
            scene.frame_set(net.slow_frame)
            if net.slow_played and context.screen and context.screen.is_animation_playing:
                bpy.ops.screen.animation_cancel(restore_frame=False)
            return {'FINISHED'}
        if not net.live:
            self.report({'ERROR'}, "Turn Live on first")
            return {'CANCELLED'}
        net.slow_frame = max(scene.frame_current, net.frame_start)
        net.slow = True
        net.scope.view = 'CLOSE'
        net.slow_played = bool(context.screen and not context.screen.is_animation_playing)
        if net.slow_played and not bpy.app.background:
            bpy.ops.screen.animation_play()
        return {'FINISHED'}
