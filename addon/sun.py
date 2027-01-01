# SPDX-License-Identifier: GPL-3.0-or-later
"""The light that reaches a solar panel from the lamps and the world of the scene.

Light is counted as Blender does: a Sun lamp gives its strength to every square metre that faces
it, other lamps spread their watts over the distance, and the background shines from all around.
What a panel gets is added up over its faces, with shadows from rays, and compared with full sun
on its widest side.

Frames ahead of the playhead have to be known, and jumping through the timeline for that would
disturb the user. So animated places are worked out from their curves. Whatever moves in another
way, such as by constraints or physics, can be read once with a button instead.
"""
import math
from collections import namedtuple

import bpy
import numpy as np
from bpy.types import Operator
from mathutils import Euler, Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

from . import components, geometry

Light = namedtuple('Light', "share way sources")     # sources: [(name, share)], the strongest first
DARK = Light(0.0, (0.0, 0.0, 1.0), ())
PIECES, RAYS = 64, 48       # pieces that a panel is cut into, and shadow rays for each lamp
SOLID = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}
SPOTS = 3                   # an area lamp counts as this many points each way
HAZE = 0.1                  # light from a clear sky, next to full sun
PLACE = ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale", "delta_location",
         "delta_rotation_euler", "delta_rotation_quaternion", "delta_scale")

_trees, _edits, _images = {}, {}, {}
_touched = set()        # objects whose mesh may have changed
_known = dict(dirty=True, key=None, scene=None, view=None)


# ---- animated values

def curves(owner):
    """{(data path, index): curve} of everything that is animated on something."""
    data = getattr(owner, 'animation_data', None)
    action, found = data and data.action, ()
    if action and getattr(action, 'layers', None):
        found = [c for layer in action.layers for strip in layer.strips if data.action_slot
                 for c in getattr(strip.channelbag(data.action_slot), 'fcurves', ())]
    elif action:
        found = getattr(action, 'fcurves', ())
    return {(c.data_path, c.array_index): c for c in found if not c.mute}


def _places(owner):
    """Whether something has curves for its place."""
    return any(path in PLACE for path, _index in curves(owner))


def moving(obj):
    """Whether curves move an object or what it hangs on."""
    while obj:
        if _places(obj):
            return True
        obj = obj.parent
    return False


def odd(obj):
    """Whether an object moves in a way that its own curves do not tell."""
    seen = set()
    while obj and obj not in seen:
        seen.add(obj)
        data = obj.animation_data
        if data and (any(not t.mute for t in data.nla_tracks) or any(d.data_path in PLACE for d in data.drivers)):
            return True
        if obj.rigid_body and obj.rigid_body.type == 'ACTIVE':
            return True
        for con in obj.constraints:
            target = getattr(con, 'target', None)
            if con.mute or not con.influence:
                continue
            if con.type == 'FOLLOW_PATH' or any(path.startswith("constraints") for path, _i in curves(obj)) \
                    or _places(obj) or target and target not in seen and (moving(target) or odd(target)):
                return True
        if obj.parent and obj.parent_type != 'OBJECT':
            return True
        obj = obj.parent
    return False


class _Then:
    """Values at one frame. Without a frame, everything as it is now."""

    def __init__(self, frame, still=None, found=None):
        """still: {object name: whether it stays in place}, and found: curves that were looked up before."""
        self.frame, self.matrices = frame, {}
        self.still, self.found = {} if still is None else still, {} if found is None else found

    def value(self, owner, path, now, index=0):
        if self.frame is None:
            return now
        name = owner.name_full, type(owner).__name__
        if name not in self.found:
            self.found[name] = curves(owner)
        curve = self.found[name].get((path, index))
        return curve.evaluate(self.frame) if curve else now

    def row(self, owner, path):
        return [self.value(owner, path, x, k) for k, x in enumerate(getattr(owner, path))]

    def matrix(self, obj):
        """The place of an object."""
        if self.frame is None:
            return obj.matrix_world
        if obj.name not in self.still:
            self.still[obj.name] = odd(obj) or not moving(obj)
        if self.still[obj.name]:
            return obj.matrix_world
        if obj.name not in self.matrices:
            if obj.rotation_mode == 'QUATERNION':
                turn = Quaternion(self.row(obj, "delta_rotation_quaternion")).normalized() \
                    @ Quaternion(self.row(obj, "rotation_quaternion")).normalized()
            elif obj.rotation_mode == 'AXIS_ANGLE':
                angle, *axis = self.row(obj, "rotation_axis_angle")
                turn = Quaternion(axis, angle)
            else:
                turn = Euler(self.row(obj, "delta_rotation_euler"), obj.rotation_mode).to_quaternion() \
                    @ Euler(self.row(obj, "rotation_euler"), obj.rotation_mode).to_quaternion()
            spot = Vector(self.row(obj, "location")) + Vector(self.row(obj, "delta_location"))
            size = [a * b for a, b in zip(self.row(obj, "scale"), self.row(obj, "delta_scale"))]
            out = Matrix.LocRotScale(spot, turn, size)
            if obj.parent:
                out = self.matrix(obj.parent) @ obj.matrix_parent_inverse @ out
            self.matrices[obj.name] = out
        return self.matrices[obj.name]


# ---- what is in the scene

def panels(scene):
    return [o for o in scene.objects if o.type == 'MESH' and o.flow_part.role == 'SOLAR' and o.flow_part.use_world]


def _lamps(scene):
    return [o for o in scene.objects if o.type == 'LIGHT' and not o.hide_render and 'flow_kind' not in o]


def _blockers(scene):
    return [o for o in scene.objects if o.type in SOLID and not o.hide_render and o.visible_shadow
            and 'flow_kind' not in o]


def _background(world):
    """[(strength owner, strength path, strength, color, source node or None)] of a world."""
    tree = world.node_tree
    if tree is None or not getattr(world, 'use_nodes', True):
        return [(world, "", 1.0, tuple(world.color), None)]
    out = []
    for node in tree.nodes:
        if node.type != 'BACKGROUND' or node.mute or not node.outputs[0].is_linked:
            continue
        color, strength = node.inputs["Color"], node.inputs["Strength"]
        source = color.links[0].from_node if color.is_linked else None
        out.append((tree, strength.path_from_id("default_value"), strength.default_value,
                    tuple(color.default_value)[:3], source))
    return [(o, p, s / len(out), c, n) for o, p, s, c, n in out]


def _facts(owner, names):
    out = []
    for name in names:
        value = getattr(owner, name, None)
        out.append(tuple(value) if hasattr(value, '__len__') and not isinstance(value, str) else value)
    return tuple(out)


def _motion(owner):
    out = []
    for (path, index), curve in curves(owner).items():
        if path.startswith("flow_"):
            continue
        for key in ("co", "handle_left", "handle_right"):
            points = np.empty(2 * len(curve.keyframe_points), np.float32)
            curve.keyframe_points.foreach_get(key, points)
            out.append((path, index, points.tobytes()))
        out.append((tuple(p.interpolation for p in curve.keyframe_points), curve.extrapolation, len(curve.modifiers)))
    return tuple(out)


def _look_over(scene):
    """See which meshes are really different. Blender also reports those that only got another material."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for name in [n for n in _touched if n in scene.objects]:
        try:
            co, tris, _world = geometry._read(scene.objects[name], depsgraph)
            now = hash((co.tobytes(), tris.tobytes()))
        except (ValueError, RuntimeError):
            now = 0
        if _edits.get(name) != now:
            _trees.pop(name, None)
            _edits[name] = now
    _touched.clear()


def signature(scene):
    """All that the light depends on, to notice changes. Only looked at again when something moved."""
    found = panels(scene)
    if not found:
        return ()
    if not _known['dirty'] and _known['scene'] == scene.name and _known['count'] == len(scene.objects):
        return _known['key']
    _touched.update(o.name for o in (*found, *_blockers(scene)) if o.name not in _edits)
    _look_over(scene)
    out, chain = [scene.flow_net.full_sun], set()
    for obj in (*found, *_lamps(scene), *_blockers(scene)):
        still = not moving(obj) or odd(obj)
        out.append((obj.name, still and tuple(round(x, 5) for row in obj.matrix_world for x in row),
                    _edits.get(obj.name, 0), str(obj.get('flow_sunlight', ""))))
        if obj.type == 'LIGHT':
            out += [_facts(obj.data, ("type", "energy", "color", "exposure", "normalize", "spot_size", "spot_blend", "shape",
                                      "size", "size_y")), _motion(obj.data)]
        while obj and obj.name not in chain:
            chain.add(obj.name)
            if _places(obj):
                out.append(_motion(obj))
            obj = obj.parent
    if scene.world:
        for owner, path, strength, color, node in _background(scene.world):
            facts = _facts(node, ("type", "sky_type", "sun_elevation", "sun_rotation", "sun_direction", "sun_disc")) if node else ()
            image = getattr(node, 'image', None)
            out.append((path, strength, color, facts, image and image.name))
            out.append(_motion(owner))
    key = tuple(out)
    if key != _known['key'] or _known['scene'] != scene.name:
        _known['view'] = None
    _known.update(dirty=False, key=key, scene=scene.name, count=len(scene.objects))
    return key


def standing(scene):
    """The frame of the timeline, where something that gives or takes the light of a panel is animated."""
    return scene.frame_current if panels(scene) and view(scene).moves else None


def changed(updates):
    """Take note of what the user did."""
    for u in updates:
        thing = u.id
        if isinstance(thing, bpy.types.Object):
            if 'flow_kind' in thing:
                continue
            if u.is_updated_geometry:
                _touched.add(thing.name)
            _known['dirty'] = True
        elif isinstance(thing, bpy.types.Light) and 'flow_kind' in thing:
            continue
        elif isinstance(thing, (bpy.types.Light, bpy.types.World, bpy.types.Action, bpy.types.NodeTree)):
            _known['dirty'] = True


def look_again():
    """Something moved without a word."""
    _known.update(dirty=True, view=None)


def forget():
    for kept in (_trees, _edits, _images, _touched):
        kept.clear()
    _known.update(dirty=True, key=None, scene=None, view=None)


# ---- light

def _tree(obj, depsgraph):
    """(rays tree, middle, radius) of an object in its own space."""
    if obj.name not in _trees:
        try:
            co, tris, _world = geometry._read(obj, depsgraph)
        except (ValueError, RuntimeError):
            _trees[obj.name] = None
        else:
            co = co.reshape(-1, 3)
            middle = (co.min(0) + co.max(0)) / 2
            _trees[obj.name] = (BVHTree.FromPolygons(co.tolist(), tris.reshape(-1, 3).tolist()), middle,
                                float(np.linalg.norm(co - middle, axis=1).max()))
    return _trees[obj.name]


def _cut(corners):
    """Split the largest triangles until there are enough pieces."""
    size = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    most = size.sum() / PIECES
    done, left = list(corners[size <= most]), list(corners[size > most])
    while left:
        a, b, c = left.pop()
        long_ = int(np.argmax([np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c)]))
        a, b, c = ((a, b, c), (b, c, a), (c, a, b))[long_]
        half = (a + b) / 2
        for piece in ((a, half, c), (half, b, c)):
            (left if np.linalg.norm(np.cross(piece[1] - piece[0], piece[2] - piece[0])) > most else done).append(piece)
    return np.array(done)


def _cosine(rng, normals):
    """A random way out of each face, as light from all around falls in."""
    spin, out = rng.random(len(normals)) * 2 * math.pi, np.sqrt((np.arange(len(normals)) + 0.5) / len(normals))
    out = rng.permutation(out)
    side = np.cross(normals, np.where(np.abs(normals[:, 2:]) < 0.9, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)))
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-12)
    return side * (out * np.cos(spin))[:, None] + np.cross(normals, side) * (out * np.sin(spin))[:, None] \
        + normals * np.sqrt(1 - out ** 2)[:, None]


class View:
    """The scene as the light sees it. Made again whenever something in it changes."""

    def __init__(self, scene):
        depsgraph = bpy.context.evaluated_depsgraph_get()
        self.scene, self.full, self.answers, self.panels = scene, scene.flow_net.full_sun, {}, {}
        self.still, self.found = {}, {}
        self.lamps = _lamps(scene)
        self.blockers = [(o, t) for o in _blockers(scene) for t in [_tree(o, depsgraph)] if t]
        self.world = _background(scene.world) if scene.world else []
        everything = [*self.lamps, *(o for o, _t in self.blockers), *panels(scene)]
        self.odd = sorted({o.name for o in everything if odd(o)})
        self.moves = any(moving(o) for o in everything) or any(curves(o.data) for o in self.lamps) \
            or bool(scene.world and (curves(scene.world) or scene.world.node_tree and curves(scene.world.node_tree)))

    def panel(self, obj):
        """(pieces in its own space, its widest area next to that of its pieces)"""
        if obj.name not in self.panels:
            depsgraph = bpy.context.evaluated_depsgraph_get()
            co, tris, _world = geometry._read(obj, depsgraph)
            corners = co.reshape(-1, 3).astype(float)[tris.reshape(-1, 3)]
            self.panels[obj.name] = _cut(corners), components.widest(geometry.shape_of(obj, depsgraph))
        return self.panels[obj.name]

    def light(self, obj, frame):
        """The Light on a panel at a frame."""
        kept = obj.get('flow_sunlight')
        if kept and self.odd:
            rows = np.array(kept['rows']).reshape(-1, 4)
            share, *way = rows[int(np.clip(frame - kept['start'], 0, len(rows) - 1))]
            return Light(float(share), tuple(way), (("Read from the timeline", float(share)),))
        key = obj.name, frame if self.moves and not self.odd else None
        if key not in self.answers:
            self.answers[key] = self._add_up(obj, _Then(key[1], self.still, self.found))
        return self.answers[key]

    def _add_up(self, obj, then):
        pieces, widest = self.panel(obj)
        world = np.array(then.matrix(obj))
        pieces = pieces @ world[:3, :3].T + world[:3, 3]
        middles = pieces.mean(axis=1)
        across = np.cross(pieces[:, 1] - pieces[:, 0], pieces[:, 2] - pieces[:, 0]) / 2
        if np.linalg.det(world[:3, :3]) < 0:
            across = -across
        areas = np.linalg.norm(across, axis=1)
        some = areas > 1e-12
        middles, across, areas = middles[some], across[some], areas[some]
        normals = across / areas[:, None]
        centre = (middles.min(0) + middles.max(0)) / 2
        reach = float(np.linalg.norm(middles - centre, axis=1).max())
        middles = middles + normals * 2e-5 * max(reach, 1e-6)
        self.solids = []
        for o, (tree, middle, radius) in self.blockers:
            place = np.array(then.matrix(o))
            if abs(np.linalg.det(place[:3, :3])) < 1e-15:
                continue
            self.solids.append((tree, np.linalg.inv(place), place[:3, :3] @ middle + place[:3, 3],
                                radius * float(np.linalg.norm(place[:3, :3], axis=0).max())))
        parts, pull = {}, np.zeros(3)

        def add(name, ways, amount, far):
            """ways: towards the light from every piece. amount: light on a face that looks straight at it."""
            nonlocal pull
            got = np.maximum(np.einsum('ij,ij->i', across, ways), 0) * amount
            total = float(got.sum())
            if total <= 1e-9 * widest * self.full:
                return
            got *= self._clear(middles, ways, far, got, centre, reach)
            parts[name] = parts.get(name, 0.0) + float(got.sum())
            pull = pull + got @ ways

        for lamp in self.lamps:
            self._lamp(lamp, then, middles, add)
        if self.world:
            self._world(then, middles, across, areas, normals, add, parts)
        share = {name: got / (widest * self.full) for name, got in parts.items() if got > 0}
        total = sum(share.values())
        if total <= 0:
            return DARK
        size = float(np.linalg.norm(pull))
        way = pull / size if size > 1e-9 else np.array((0.0, 0.0, 1.0))
        if size <= 1e-9:        # only the surroundings shine: what comes from above shows best
            front = normals[int(np.argmax(areas * (1 + normals[:, 2])))]
            way = front
        return Light(total, tuple(float(x) for x in way), tuple(sorted(share.items(), key=lambda x: -x[1])))

    def _lamp(self, lamp, then, middles, add):
        data, place = lamp.data, np.array(then.matrix(lamp))
        power = then.value(data, "energy", data.energy) * sum(
            then.value(data, "color", x, k) for k, x in enumerate(data.color)) / 3
        power *= 2 ** then.value(data, "exposure", getattr(data, 'exposure', 0.0))
        if power <= 0:
            return
        spot, back = place[:3, 3], place[:3, 2] / max(np.linalg.norm(place[:3, 2]), 1e-12)     # lamps shine along -Z
        if data.type == 'SUN':
            add(lamp.name, np.broadcast_to(back, middles.shape), np.full(len(middles), power), None)
            return
        spots = [spot]
        if data.type == 'AREA':
            high = data.size_y if data.shape in {'RECTANGLE', 'ELLIPSE'} else data.size
            steps = (np.arange(SPOTS) + 0.5) / SPOTS - 0.5
            spots = [spot + place[:3, 0] * x * data.size + place[:3, 1] * y * high for x in steps for y in steps]
            if not getattr(data, 'normalize', True):
                power *= data.size * high
        for at in spots:
            ways = at - middles
            far = np.maximum(np.linalg.norm(ways, axis=1), 1e-6)
            ways = ways / far[:, None]
            facing = ways @ back
            if data.type == 'AREA':
                amount = power / len(spots) * np.maximum(facing, 0) / (math.pi * far ** 2)
            else:
                amount = power / (4 * math.pi * far ** 2)
                if data.type == 'SPOT':
                    edge = math.cos(then.value(data, "spot_size", data.spot_size) / 2)
                    soft = max((1 - edge) * then.value(data, "spot_blend", data.spot_blend), 1e-6)
                    t = np.clip((facing - edge) / soft, 0, 1)
                    amount = amount * t * t * (3 - 2 * t)
            add(lamp.name, ways, amount, far)

    def _world(self, then, middles, across, areas, normals, add, parts):
        rng = np.random.default_rng(3)
        pick = np.searchsorted(np.cumsum(areas) / areas.sum(), (np.arange(2 * RAYS) + 0.5) / (2 * RAYS))
        pick = np.minimum(pick, len(areas) - 1)
        ways = _cosine(rng, normals[pick])
        free = None
        for owner, path, strength, color, node in self.world:
            strength = then.value(owner, path, strength)
            kind = node.type if node else None
            if strength <= 0:
                continue
            if kind == 'TEX_SKY':
                # Its brightness depends on the exposure that the user picked, so it counts as the real sun.
                up, turn = self._sky(node, then, owner)
                if up > 0:
                    air = 1 / (math.sin(up) + 0.50572 * (math.degrees(up) + 6.07995) ** -1.6364)
                    straight = 1.353 * 0.7 ** (air ** 0.678)
                    way = np.array((math.cos(up) * math.sin(turn), math.cos(up) * math.cos(turn), math.sin(up)))
                    add("Sky", np.broadcast_to(way, middles.shape), np.full(len(middles), straight * self.full), None)
                    level = np.where(ways[:, 2] > 0, HAZE * 2 * min(1.0, 3 * math.sin(up)) * self.full, 0.0)
                else:
                    level = 0.0
            elif kind == 'TEX_ENVIRONMENT' and node.image:
                level = strength * math.pi * _sample(node.image, ways)
            else:
                level = strength * math.pi * sum(color) / 3
            if free is None:
                free = np.array([not self._hit(p, w, 1e9) for p, w in zip(middles[pick], ways)], float)
            # A panel uses one side, and the surroundings shine on both.
            got = float((free * level).mean()) * areas.sum() / 2
            name = "Sky" if kind == 'TEX_SKY' else "World"
            parts[name] = parts.get(name, 0.0) + got

    @staticmethod
    def _sky(node, then, tree):
        if node.sky_type in {'PREETHAM', 'HOSEK_WILKIE'}:
            x, y, z = Vector(node.sun_direction).normalized()
            return math.asin(max(min(z, 1), -1)), math.atan2(x, y)
        return tuple(then.value(tree, node.path_from_id(key), getattr(node, key)) for key in ("sun_elevation", "sun_rotation"))

    def _hit(self, point, way, far):
        for tree, back, _middle, _radius in self.solids:
            line = back[:3, :3] @ way
            if tree.ray_cast(Vector(back[:3, :3] @ point + back[:3, 3]), Vector(line),
                             far * float(np.linalg.norm(line)))[0] is not None:
                return True
        return False

    def _clear(self, points, ways, far, got, centre, reach):
        """Share of the light that gets past everything else, for each piece."""
        lit = np.nonzero(got > 1e-6 * got.max())[0]
        middle = (got @ ways) / got.sum()
        middle /= max(np.linalg.norm(middle), 1e-12)
        spread = float(np.linalg.norm(ways[lit] - middle, axis=1).max())
        most = float(far.max()) if far is not None else 1e9
        near = []
        for solid in self.solids:       # those that can be in the way at all
            _tree_, _back, spot, radius = solid
            gap = spot - centre
            along = float(gap @ middle)
            aside = float(np.linalg.norm(gap - along * middle))
            wide = radius + reach
            if along > -wide and along < most + wide and aside < wide + spread * max(along + wide, 0):
                near.append(solid)
        if not near:
            return 1.0
        if len(lit) > RAYS:
            steps = np.cumsum(got[lit]) / got[lit].sum()
            rays = lit[np.minimum(np.searchsorted(steps, (np.arange(RAYS) + 0.5) / RAYS), len(lit) - 1)]
        else:
            rays = lit
        kept, self.solids = self.solids, near
        try:
            free = np.array([not self._hit(points[k], ways[k], 0.999 * far[k] if far is not None else 1e9) for k in rays], float)
        finally:
            self.solids = kept
        if len(lit) > RAYS:
            return float(free.mean())
        out = np.zeros(len(points))
        out[rays] = free
        return out


def _sample(image, ways):
    """How bright an environment picture is in some directions."""
    key = image.name, tuple(image.size)
    if key not in _images:
        wide, high = image.size
        if not wide or not high:
            _images[key] = np.zeros((1, 1))
        else:
            data = np.empty(wide * high * image.channels, np.float32)
            image.pixels.foreach_get(data)
            data = data.reshape(high, wide, image.channels)[..., :3].mean(-1)
            rows, cols = (np.linspace(0, n, min(n, m) + 1).astype(int)[:-1] for n, m in ((high, 64), (wide, 128)))
            data = np.add.reduceat(np.add.reduceat(data, rows, 0), cols, 1)
            data /= np.outer(np.diff(np.r_[rows, high]), np.diff(np.r_[cols, wide]))
            _images[key] = data
    data = _images[key]
    across = 0.5 - np.arctan2(ways[:, 1], ways[:, 0]) / (2 * math.pi)
    up = 0.5 + np.arctan2(ways[:, 2], np.hypot(ways[:, 0], ways[:, 1])) / math.pi
    return data[np.minimum((up * data.shape[0]).astype(int), data.shape[0] - 1),
                np.minimum((across % 1 * data.shape[1]).astype(int), data.shape[1] - 1)]


def view(scene):
    """The View of a scene as it is now."""
    signature(scene)
    if _known['view'] is None:
        _known['view'] = View(scene)
    return _known['view']


def light(scene, obj, frame):
    """The Light on a panel at a frame."""
    return view(scene).light(obj, frame)


def needs_reading(scene):
    """Names of what moves in a way that curves do not tell."""
    return view(scene).odd if panels(scene) else []


def track(scene, obj, rest, frame):
    """(turn, shift) that take an animated panel from where it was measured to its place at a frame."""
    if odd(obj) or not moving(obj):
        return None
    now = np.array(_Then(frame).matrix(obj)) @ np.linalg.inv(rest)
    return now[:3, :3], now[:3, 3]


def text(found):
    """'84% of full sun: Sun 70%, World 14%'"""
    parts = [f"{name} {share * 100:.0f}%" for name, share in found.sources[:3] if share >= 0.005]
    return f"{found.share * 100:.0f}% of full sun" + (f" ({', '.join(parts)})" if parts else "")


class FLOW_OT_read_light(Operator):
    bl_idname = "flow_sim.read_light"
    bl_label = "Read Light from the Timeline"
    bl_description = "Go through the timeline once and store the light on every panel that uses the world. For scenes in " \
                     "which constraints, physics or drivers move things. Press it again after changes"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene, found = context.scene, panels(context.scene)
        start, end, home = scene.flow_net.frame_start, scene.frame_end, scene.frame_current
        rows = {o.name: [] for o in found}
        for obj in found:
            if 'flow_sunlight' in obj:
                del obj['flow_sunlight']
        context.window_manager.progress_begin(start, end + 1)
        try:
            for frame in range(start, end + 1):
                scene.frame_set(frame)
                now = View(scene)
                for obj in found:
                    got = now._add_up(obj, _Then(None))
                    rows[obj.name] += [got.share, *got.way]
                context.window_manager.progress_update(frame)
        finally:
            scene.frame_set(home)
            context.window_manager.progress_end()
        for obj in found:
            obj['flow_sunlight'] = {'start': start, 'rows': rows[obj.name]}
        _known['dirty'] = True
        self.report({'INFO'}, f"Read the light of {end + 1 - start} frames")
        return {'FINISHED'}


CLASSES = (FLOW_OT_read_light,)
