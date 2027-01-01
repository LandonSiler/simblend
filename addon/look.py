# SPDX-License-Identifier: GPL-3.0-or-later
"""Animated looks of the fluid and of the electricity.

One mesh holds everything a look can need: a small table with the level, travel and
speed of every stretch at every frame, the routes, seeds for moving pieces, points
inside each part, closed bodies of the tanks and tubes for the pipes. Geometry nodes
turn that into the chosen look, so a look can change without calculating again, and
playback needs neither handlers nor the add-on.
"""
import colorsys
import math
import zlib

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import build, clock, components, core, geometry, sun
from .model import COLUMNS, TUBES

TABLE, ROUTE, MOVER, CONTENT, BUBBLE, TANK, CUTTER, SOLID, TUBE, ARC, AURA, HEAT, GROUND, CHARGE, PHOTON = range(15)
VERSION = 15        # of the nodes. Files with older ones get them made again
STEPS = 48          # samples along each route
MOST = 3            # movers are stored for this many times the wanted number
FULL = 1e9          # level of parts that are always full
CONTENTS = ('NONE', 'DOTS', 'LIQUID', 'BLOCKS')
MOVERS = ('NONE', 'STREAKS', 'ARROWS', 'BLOCKS', 'BUBBLES', 'LIGHTNING', 'WAVES')
SHELLS = 3          # waves of heat around a hot resistor
STRANDS = 3         # arcs along each cable
JAG = 4             # rings of an arc between two of its corners
STORES = {'TANK', 'BATTERY'}
CHARGED = {'BATTERY', 'CAPACITOR'}
SLICES = 16         # heights at which the skin of a battery is cut, so its top stays level
PHOTONS = 90        # pieces of light on a panel in full sun

DEFAULTS = {
    'contents': 'DOTS', 'movers': 'STREAKS', 'speed': 1.0, 'amount': 1.0, 'size': 1.0,
    'length': 3.0, 'dot_size': 1.0, 'drift': 0.3, 'waves': 0.3, 'bubbles': 0.0, 'foam': 0.0,
    'pulse': 0.0, 'pulse_spacing': 4.0, 'swell': 0.0, 'tint': 0.0, 'tint_color': (0.02, 0.3, 0.8),
    'opacity': 0.6, 'gloss': 0.8, 'glow': 0.3, 'piece_opacity': 1.0, 'piece_glow': 1.0,
    'softness': 0.0, 'reach': 1.0, 'aura': 0.0, 'heat': 1.0, 'photons': 1.0,
}
STYLES = {
    'Particles': {},
    'Clear Water': {
        'contents': 'LIQUID', 'movers': 'BUBBLES', 'amount': 0.5, 'size': 0.8, 'waves': 0.35,
        'bubbles': 0.15, 'foam': 0.25, 'opacity': 0.55, 'gloss': 0.95, 'glow': 0.25},
    'Fizzy': {
        'contents': 'LIQUID', 'movers': 'BUBBLES', 'amount': 2.0, 'size': 0.9, 'waves': 0.6,
        'bubbles': 1.0, 'foam': 0.7, 'opacity': 0.45, 'gloss': 0.9, 'glow': 0.3},
    'Blocks': {
        'contents': 'BLOCKS', 'movers': 'BLOCKS', 'amount': 0.5, 'size': 3.0, 'gloss': 0.2,
        'glow': 0.45, 'piece_glow': 0.7},
    'Flow Arrows': {
        'contents': 'LIQUID', 'movers': 'ARROWS', 'amount': 0.3, 'size': 4.0, 'waves': 0.0,
        'opacity': 0.25, 'gloss': 0.3, 'glow': 0.35, 'piece_glow': 1.6},
    'Neon Pulse': {
        'contents': 'LIQUID', 'movers': 'NONE', 'waves': 0.2, 'pulse': 1.0, 'pulse_spacing': 5.0,
        'swell': 0.12, 'opacity': 0.4, 'gloss': 0.6, 'glow': 0.35},
    'Streamlines': {
        'contents': 'NONE', 'movers': 'STREAKS', 'amount': 1.6, 'size': 0.6, 'length': 14.0,
        'piece_glow': 1.5},
    'Lava': {
        'contents': 'LIQUID', 'movers': 'NONE', 'speed': 0.4, 'waves': 0.8, 'bubbles': 0.25,
        'pulse': 0.6, 'pulse_spacing': 3.0, 'swell': 0.2, 'tint': 1.0,
        'tint_color': (0.9, 0.07, 0.003), 'opacity': 1.0, 'gloss': 0.25, 'glow': 0.9},
    'Slime': {
        'contents': 'LIQUID', 'movers': 'BUBBLES', 'speed': 0.5, 'amount': 0.5, 'size': 1.5,
        'waves': 1.0, 'bubbles': 0.4, 'pulse': 0.15, 'pulse_spacing': 3.0, 'swell': 0.3,
        'tint': 1.0, 'tint_color': (0.12, 0.75, 0.05), 'opacity': 0.75, 'gloss': 0.9, 'glow': 0.3},
    'Mist': {
        'contents': 'DOTS', 'movers': 'BUBBLES', 'amount': 1.2, 'size': 4.0, 'dot_size': 4.5,
        'drift': 1.0, 'speed': 0.6, 'tint': 0.4, 'tint_color': (0.75, 0.85, 1.0),
        'piece_opacity': 0.16, 'piece_glow': 0.7, 'softness': 1.0},
}

POWER_STYLES = {
    'Charges': {},
    'Lightning': {
        'contents': 'LIQUID', 'movers': 'LIGHTNING', 'amount': 2.0, 'size': 1.6, 'reach': 1.7,
        'waves': 0.0, 'opacity': 0.2, 'glow': 0.7, 'piece_glow': 4.0, 'aura': 0.7, 'tint': 0.85,
        'tint_color': (0.04, 0.28, 1.0)},
    'Tesla Coil': {
        'contents': 'LIQUID', 'movers': 'LIGHTNING', 'amount': 3.0, 'size': 1.3, 'reach': 2.8,
        'speed': 1.5, 'waves': 0.0, 'opacity': 0.3, 'glow': 1.0, 'piece_glow': 4.0, 'aura': 1.2,
        'tint': 0.9, 'tint_color': (0.3, 0.03, 1.0)},
    'Energy Pulse': {
        'contents': 'LIQUID', 'movers': 'NONE', 'waves': 0.0, 'pulse': 1.5, 'pulse_spacing': 4.0,
        'swell': 0.2, 'opacity': 0.5, 'gloss': 0.6, 'glow': 0.6, 'aura': 0.6},
    'Sine Wave': {
        'contents': 'LIQUID', 'movers': 'WAVES', 'size': 2.0, 'reach': 2.6, 'waves': 0.0,
        'opacity': 0.12, 'glow': 0.5, 'piece_glow': 4.0, 'aura': 0.4, 'tint': 0.9,
        'tint_color': (0.03, 0.9, 0.2)},
    'Three Phase': {
        'contents': 'LIQUID', 'movers': 'WAVES', 'amount': 3.0, 'size': 1.8, 'reach': 2.8,
        'waves': 0.0, 'opacity': 0.12, 'glow': 0.5, 'piece_glow': 3.0, 'aura': 0.4},
    'Power Arrows': {
        'contents': 'LIQUID', 'movers': 'ARROWS', 'amount': 0.3, 'size': 4.0, 'waves': 0.0,
        'opacity': 0.25, 'gloss': 0.3, 'glow': 0.5, 'piece_glow': 2.0},
    'Power Blocks': {
        'contents': 'BLOCKS', 'movers': 'BLOCKS', 'amount': 0.5, 'size': 3.0, 'gloss': 0.2,
        'glow': 0.45, 'piece_glow': 1.0},
    'Neon Cable': {
        'contents': 'LIQUID', 'movers': 'NONE', 'waves': 0.0, 'opacity': 0.9, 'gloss': 0.5,
        'glow': 2.0, 'aura': 1.0, 'tint': 0.9, 'tint_color': (1.0, 0.03, 0.35)},
    'Embers': {
        'contents': 'DOTS', 'movers': 'BUBBLES', 'amount': 2.0, 'size': 1.6, 'drift': 1.0,
        'speed': 0.7, 'piece_glow': 2.5, 'aura': 0.5, 'tint': 0.95,
        'tint_color': (1.0, 0.12, 0.005)},
}
READY = {'FLUID': STYLES, 'ELECTRIC': POWER_STYLES}


# ---- geometry of the bodies

def _closed(bm):
    return bool(bm.edges) and all(len(e.link_faces) == 2 for e in bm.edges)


def _body(shape, tank):
    """Closed, outward-facing mesh of what a part holds, as (points, triangles)."""
    bm = bmesh.new()
    basin = shape.basin() if tank else None
    if basin:
        half = basin[3] / 2
        points = basin[1]
        for corner in np.ndindex(2, 2, 2):
            for p in points[_outer(points)]:
                bm.verts.new(p + half * (2 * np.array(corner) - 1))
    else:
        tris = shape.cavity()[3]
        used, index = np.unique(tris, return_inverse=True)
        verts = [bm.verts.new(v) for v in shape.verts[used]]
        for tri in index.reshape(-1, 3):
            try:
                bm.faces.new([verts[i] for i in tri])
            except ValueError:
                pass        # the same triangle twice
        if not _closed(bm):
            bmesh.ops.holes_fill(bm, edges=bm.edges[:])
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
    if not _closed(bm):
        spots = [v.co.copy() for v in bm.verts]
        bm.clear()
        found = bmesh.ops.convex_hull(bm, input=[bm.verts.new(p) for p in spots])
        loose = list({v for v in found['geom_interior'] + found['geom_unused']
                      if isinstance(v, bmesh.types.BMVert)})
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    size = max((max(v.co[k] for v in bm.verts) - min(v.co[k] for v in bm.verts))
               for k in range(3))
    # Just inside the wall, so the two surfaces never flicker through each other.
    thick = bm.calc_volume() / max(sum(f.calc_area() for f in bm.faces), 1e-12)
    inset = min(size * 0.006, thick * 0.06)
    points = np.array([v.co - v.normal * inset for v in bm.verts])
    bm.verts.index_update()
    faces = np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    return points, faces


def _outer(points):
    """The highest and lowest points of each column, enough for a hull."""
    _, column = np.unique(np.round(points[:, :2], 6), axis=0, return_inverse=True)
    order = np.lexsort((points[:, 2], column.ravel()))
    sorted_ = column.ravel()[order]
    first = np.r_[True, sorted_[1:] != sorted_[:-1]]
    return order[first | np.r_[first[1:], True]]


def _cutter(low, high, cells=26):
    """A box around a tank whose top is a fine grid. Returns points, quads and top flags."""
    pad = 0.02 * (high - low) + 1e-6
    low, high = low - pad, high + pad
    size = high[:2] - low[:2]
    nx, ny = np.clip(np.ceil(size / size.max() * cells), 2, cells).astype(int) + 1
    x, y = np.linspace(low[0], high[0], nx), np.linspace(low[1], high[1], ny)
    grid = np.stack(np.meshgrid(x, y, indexing='ij'), -1).reshape(-1, 2)
    count = len(grid)
    points = np.vstack((np.c_[grid, np.full(count, high[2])], np.c_[grid, np.full(count, low[2])]))
    at = np.arange(count).reshape(nx, ny)
    a, b, c, d = at[:-1, :-1], at[1:, :-1], at[1:, 1:], at[:-1, 1:]
    top = np.stack((a, b, c, d), -1).reshape(-1, 4)
    rim = np.concatenate((at[:, 0], at[-1, 1:], at[-2::-1, -1], at[0, -2:0:-1]))
    after = np.roll(rim, -1)
    sides = np.stack((rim, rim + count, after + count, after), -1)
    return points, np.vstack((top, top[:, ::-1] + count, sides)), np.arange(2 * count) < count


def _frames(path, samples):
    """Evenly spaced centres with two steady directions across the path."""
    total = float(geometry.path_lengths(path)[-1])
    found = core.frames(path, samples)
    if found is not None:
        return *found, total
    centre = geometry.along(path, np.linspace(0, total, samples))
    way = np.gradient(centre, axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-12)
    (x, y, z), sides = np.cross(way[0], (0.31, 0.52, 0.79)).tolist(), []
    for a, b, c in way.tolist():        # plain numbers, as each step needs the one before
        off = x * a + y * b + z * c
        x, y, z = x - a * off, y - b * off, z - c * off
        size = max(math.sqrt(x * x + y * y + z * z), 1e-12)
        x, y, z = x / size, y / size, z / size
        sides.append((x, y, z))
    sides = np.array(sides)
    return centre, sides, np.cross(way, sides), total


def _tube(path, radius, tree, caps, round_=14):
    """Tube inside a pipe of any section. Returns points, faces, distances and directions."""
    total = float(geometry.path_lengths(path)[-1])
    rings = int(np.clip(total / max(0.6 * radius, 1e-9), 2, 160)) + 1
    centre, side, up, total = _frames(path, rings)
    angle = np.arange(round_) / round_ * 2 * math.pi
    ways = np.cos(angle)[None, :, None] * side[:, None] + np.sin(angle)[None, :, None] * up[:, None]
    if tree:
        reach = [tree.ray_cast(at, way, 3 * radius)[3] or radius for at, row in zip(centre.tolist(), ways.tolist()) for way in row]
        ways = ways * (0.86 * np.clip(reach, 0.2 * radius, 3 * radius)).reshape(rings, round_, 1)
    else:
        ways = ways * 0.86 * radius
    points, ways = (centre[:, None] + ways).reshape(-1, 3), ways.reshape(-1, 3)
    at = np.arange(rings * round_).reshape(rings, round_)
    next_ = np.roll(at, -1, axis=1)
    faces = np.stack((at[:-1], next_[:-1], next_[1:], at[1:]), -1).reshape(-1, 4)
    ends = [at[k][::way].tolist() for k, way in ((0, -1), (-1, 1)) if caps[k]]
    if ends:
        faces = [*faces.tolist(), *ends]
    return points, faces, np.repeat(np.linspace(0, total, rings), round_), ways


class _Store:
    """Collects points with their attributes and faces.

    What belongs to one part is collected once and kept (see _pieces). There a row counts from the part: 0 is its own row and
    1 + k that of its route k, and place() fills in where those are now.
    """

    KEYS = {'kind': 1, 'row': 1, 'base': 1, 'a': 1, 'b': 1, 'c': 1, 'd': 1, 'e': 1, 'f': 1, 'g': 1,
            'side': 3, 'up': 3}
    WHOLE = {'kind', 'row', 'base'}

    def __init__(self):
        self.chunks, self.count = [], 0     # (points, corners of the faces, corners of each face, attributes)

    def add(self, kind, points, faces=(), **data):
        points = np.asarray(points, np.float32).reshape(-1, 3)
        if isinstance(faces, np.ndarray):
            corners, sizes = faces.astype(np.int32).ravel(), np.full(len(faces), faces.shape[-1], np.int32)
        else:
            corners = np.array([i for f in faces for i in f], np.int32)
            sizes = np.array([len(f) for f in faces], np.int32)
        data = {key: value if np.ndim(value) == 0 else np.asarray(value, np.int32 if key in self.WHOLE else np.float32)
                for key, value in data.items()}
        self.chunks.append((points, corners, sizes, {**data, 'kind': kind}))
        self.count += len(points)

    def place(self, piece, rows, base=0):
        """Take over what was kept of a part. rows: the row of the part and those of its routes."""
        for points, corners, sizes, data in piece.chunks:
            self.chunks.append((points, corners, sizes, {**data, 'row': rows[data.get('row', 0)], 'base': data.get('base', 0) + base}))
        self.count += piece.count

    def mesh(self, name, mesh=None):
        if mesh:
            mesh.clear_geometry()
        mesh = mesh or bpy.data.meshes.new(name)
        starts = np.cumsum([0] + [len(c[0]) for c in self.chunks])
        sizes = np.concatenate([c[2] for c in self.chunks])
        mesh.vertices.add(self.count)
        mesh.vertices.foreach_set("co", np.concatenate([c[0] for c in self.chunks]).ravel())
        if len(sizes):
            corners = np.concatenate([c[1] + at for c, at in zip(self.chunks, starts.tolist())])
            mesh.loops.add(len(corners))
            mesh.loops.foreach_set("vertex_index", corners.astype(np.int32))
            mesh.polygons.add(len(sizes))
            mesh.polygons.foreach_set("loop_start", (np.cumsum(sizes) - sizes).astype(np.int32))
            flat = mesh.attributes.get("sharp_face") or mesh.attributes.new("sharp_face", 'BOOLEAN', 'FACE')
            flat.data.foreach_set("value", np.ones(len(sizes), bool))
        for key, width in self.KEYS.items():
            kind = 'FLOAT_VECTOR' if width > 1 else 'INT' if key in self.WHOLE else 'FLOAT'
            attr = mesh.attributes.new(f"look_{key}", kind, 'POINT')
            field, dtype = build.FIELDS[kind]
            values = np.zeros((self.count, width) if width > 1 else self.count, dtype)
            for (*_, data), a, b in zip(self.chunks, starts.tolist(), starts[1:].tolist()):
                if key in data:
                    values[a:b] = data[key]
            attr.data.foreach_set(field, values.ravel())
        mesh.update(calc_edges=True)
        return mesh


def table(parts, level, values, share, ride, moved, top, places=None, fizz=None):
    """The first points of a look: level, travel, speed and direction of every stretch.

    One row per part, then one per route, then one per solar panel with its shift and its turn.
    values: the table of a record. top: the strongest current through any part. places: see tracks().
    Batteries and capacitors also have their charge in e and the way that it changes in f, and
    panels their light in g and its two angles in b and d. fizz: how much gas comes up in every part, which tanks have in e.
    """
    def get(key):
        return values[:, :, COLUMNS.index(key)]

    through, warmth, many = get('flow'), get('warmth'), 0 if places is None else places.shape[1]
    frames, first, last = len(level), len(parts), len(parts) + share.shape[1]
    rows = last + many
    out = {'a': np.full((frames, rows), FULL), **{k: np.zeros((frames, rows)) for k in 'bcdefg'}}
    if many:
        for k, key in enumerate('abcdefg'):
            out[key][:, last:] = places[:, :, k]
    out['a'][:, :first] = level
    out['c'][:, :first] = np.sqrt(np.minimum(through / max(top, 1e-30), 1))
    out['d'][:, :first] = np.minimum(np.maximum(warmth, 0) / 300, 2) ** 0.7
    out['b'][:, first:last], out['c'][:, first:last] = ride, np.sqrt(np.minimum(share, 1))
    out['d'][:, first:last] = np.sign(moved)
    for k, part in enumerate(parts):
        if part.role in CHARGED:
            into = get('watts')[:, k] * (-1 if part.role == 'BATTERY' else 1)
            some = through[:, k] > 1e-4 * max(top, 1e-30)
            out['e'][:, k] = get('fill')[:, k]
            out['f'][:, k] = np.sign(into) * some * np.maximum(out['c'][:, k], 0.35)
        elif part.role == 'SOLAR':
            out['g'][:, k], out['b'][:, k], out['d'][:, k] = get('light')[:, k], get('azimuth')[:, k], get('elevation')[:, k]
        elif part.role == 'TANK' and fizz is not None:
            out['e'][:, k] = np.sqrt(np.clip(np.nan_to_num(fizz[:, k]) * 20, 0, 1))
    return out


def fizz(sim, domain, rec):
    """Gas that comes up in every part, as a share of its water each second, or None."""
    return np.asarray(rec['life'], float)[:, :, -1] if domain == 'FLUID' and sim.reacts else None


def tracks(scene, parts, frames):
    """Shift and turn of every solar panel since it was measured: (frames, panels, 7)."""
    found = [p for p in parts if p.role == 'SOLAR']
    out = np.zeros((len(frames), len(found), 7))
    out[:, :, 3] = 1.0
    for k, part in enumerate(found):
        for f, frame in enumerate(frames):
            moved = sun.track(scene, part.obj, part.shape.matrix, frame)
            if moved is None:
                break
            out[f, k, :3] = moved[1]
            out[f, k, 3:] = Matrix(moved[0]).to_quaternion()
    return out


def bake(sim, domain, scene, points, field, routes):
    """The object that draws the fluid or the electricity.

    points: a display.Points with the places inside the parts.
    routes: a display.Routes with the paths that it moves along.
    """
    from . import display
    rec = sim.record[domain]
    frames = len(rec['q'])
    push = routes.drive(rec['q'])
    share, moved = routes.follow(rec['q'], float(push.max()) if push.size else 0.0)
    ride = np.concatenate((np.zeros((1, moved.shape[1])), np.cumsum(moved, axis=0)[:-1]))
    rows = table(points.parts, display.levels(sim, points.parts, rec), rec['table'], share, ride, moved,
                 float(rec['table'][:, :, 1].max()),
                 tracks(sim.scene, points.parts, range(sim.net.frame_start, sim.net.frame_start + frames)), fizz(sim, domain, rec))
    mesh = fill(sim, domain, points, routes, rows)
    return make(scene, domain, mesh, field, frames, rows['a'].shape[1], sim.net.frame_start)


FINE = {'LOW': 0.5, 'MEDIUM': 1.0, 'HIGH': 2.0}


_kept = {}          # what the looks of the parts are made of, so that only what changed is made again


def _pieces(sim, domain, points, routes):
    """What belongs to each part: (key of what it depends on, what makes it, its rows, its base)."""
    parts, fluid, fine = points.parts, domain == 'FLUID', FINE[sim.net.detail]
    first, own = len(parts), {}
    for r, owner in enumerate(routes.owners):
        own.setdefault(owner, []).append(first + r)
    panels, suns = first + len(routes.paths), 0
    for k, part in enumerate(parts):
        shape, rows = part.shape.serial, [k, *own.get(k, ())]
        if part.role in TUBES:
            yield (('PIPE', shape, part.mesh_radius, tuple(seg[3:] for seg in part.segments)),
                   lambda store, part=part: _add_pipe(store, part, routes), rows, 0)
            continue
        small = part.obj.flow_bench.kind            # boards and small parts would vanish in an aura, as in a fog
        seed = zlib.crc32(part.obj.name.encode())
        if not fluid:
            if not small:
                yield ('AURA', shape), lambda store, part=part: _add_aura(store, part), rows, 0
            if part.role == 'RESISTOR':
                yield ('HEAT', shape), lambda store, part=part: _add_heat(store, part), rows, 0
            elif part.role in CHARGED:
                yield ('CHARGE', shape), lambda store, part=part: _add_charge(store, part), rows, 0
            elif part.role == 'SOLAR':
                yield ('PHOTONS', shape, fine, seed), lambda store, part=part, seed=seed: _add_photons(store, part, fine, np.random.default_rng(seed)), rows, panels + suns
                suns += 1
        # A simple model shows its own machine, and a second body inside of a board shows through it as grain
        if small or part.role not in STORES and 'flow_model' in part.obj.data:
            continue
        yield (('BODY', shape, fluid, fine, seed, part.role),
               lambda store, part=part, seed=seed: _add_body(store, part, fluid, fine, np.random.default_rng(seed)), rows, 0)
    for r, path in enumerate(routes.paths):
        key = path.tobytes()
        yield ('ROUTE', key), lambda store, path=path: _add_route(store, path), [first + r], 0
        if not fluid:
            yield ('ARCS', key, routes.radii[r]), lambda store, path=path, wide=routes.radii[r]: _add_arcs(store, path, wide), [first + r], 0


def making(sim, domain, points, routes):
    """Make ready what a look needs and isn't there yet, with a pause after each piece."""
    for key, make_, _rows, _base in _pieces(sim, domain, points, routes):
        if key not in _kept:
            store = _kept[key] = _Store()
            make_(store)
            yield


def clear(used=()):
    """Forget the pieces that no part needs any more."""
    for key in [k for k in _kept if k not in used]:
        del _kept[key]


def fill(sim, domain, points, routes, rows, mesh=None, used=None):
    """Everything that a look can need, in a new mesh or in a given one. used: a set that gets the keys of the pieces that are in it."""
    return gather(sim, domain, points, routes, rows, used).mesh(f"{'Fluid' if domain == 'FLUID' else 'Electric'} Look", mesh)


def gather(sim, domain, points, routes, rows=None, used=None):
    """The same as a store. Without rows it has no table."""
    for _pause in making(sim, domain, points, routes):
        pass
    store, rng = _Store(), np.random.default_rng(0)
    parts, contents, fluid, fine = points.parts, points.contents, domain == 'FLUID', FINE[sim.net.detail]
    first = len(parts)
    if rows:
        store.add(TABLE, np.zeros((rows['a'].size, 3)), **{k: x.ravel() for k, x in rows.items()})
    pieces = list(_pieces(sim, domain, points, routes))
    start = store.count
    for key, _make, own, _base in pieces:
        if key[0] == 'ROUTE':
            store.place(_kept[key], own)

    lengths = np.maximum(routes.lengths, 1e-9)
    counts = np.maximum(np.rint(MOST * fine * sim.net.particles * lengths / max(lengths.sum(), 1e-9)),
                        2 * MOST)
    for r, n in enumerate(counts.astype(int) if sim.net.particles else ()):
        angle, out = rng.random(n) * 2 * math.pi, 0.72 * routes.radii[r] * np.sqrt(rng.random(n))
        store.add(MOVER, routes.paths[r][:1].repeat(n, 0), row=first + r, base=start + r * STEPS,
                  a=(np.arange(n) + rng.random(n)) / n, b=np.cos(angle) * out,
                  c=np.sin(angle) * out, d=rng.permutation(n) / n * MOST, e=routes.radii[r] * 0.13,
                  side=np.array((lengths[r], 0, 0)))

    # A simple model shows its own machine, so there is nothing to see inside.
    machines = {k for k, part in enumerate(parts) if part.role not in STORES | set(TUBES)
                and 'flow_model' in part.obj.data}
    for k, places, jitter, spacing in contents:
        if k in machines:
            continue
        tubes = parts[k].role in TUBES
        store.add(CONTENT, places, row=k, side=jitter, b=float(not tubes), c=spacing,
                  e=spacing * (0.2 if parts[k].role in STORES else 0.14) if not tubes
                  else 0.45 * parts[k].mesh_radius)
    for key, _make, own, base in pieces:
        if key[0] != 'ROUTE':
            store.place(_kept[key], own, base)
    if not fluid:
        for path, size in routes.grounds:
            _add_ground(store, path, size)
    if used is not None:
        used.update(key for key, *_ in pieces)
    return store


def _add_route(store, path):
    centre, side, up, _ = _frames(path, STEPS)
    store.add(ROUTE, centre, side=side, up=up)


def _add_body(store, part, fluid, fine, rng):
    """What a part holds, as a closed body."""
    points, faces = _body(part.shape, part.role == 'TANK')
    if part.role not in STORES:
        middle = (points.min(0) + points.max(0)) / 2
        store.add(SOLID, middle + (points - middle) * 0.8, faces)
        return
    low, high = points.min(0), points.max(0)
    size = float((high - low).max())
    store.add(TANK, points, faces, b=low[2], c=size, d=high[2])
    box, quads, top = _cutter(low, high, round(26 * math.sqrt(fine)))
    store.add(CUTTER, box, quads, a=top, b=low[2], c=size, d=high[2])
    if fluid:
        _add_bubbles(store, points, faces, size, rng)


def make(scene, domain, mesh, field, frames, rows, start):
    """The object that shows a filled mesh."""
    fluid = domain == 'FLUID'
    name = "Fluid" if fluid else "Electric"
    mats = [_material(f"{name} Body", 'BODY'), _material(f"{name} Pieces", 'PIECES')]
    if not fluid:
        mats += [_material("Electric Arcs", 'ARCS'), _material("Electric Aura", 'AURA'),
                 _material("Radiant Heat", 'HEAT'), _material("Ground", 'GROUND'),
                 _material("Charge Level", 'CHARGE'), _material("Light", 'PHOTON')]
    for mat in mats:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(f"{name} Look", mesh)
    scene.collection.objects.link(obj)
    obj.modifiers.new("Flow Look", 'NODES').node_group = _nodes(field, frames, rows, start, mats)
    obj.hide_select = True
    for key, val in {'flow_kind': 'LOOK', 'flow_look': VERSION, 'flow_unit_type': domain, 'flow_frames': frames,
                     'flow_frame_start': start}.items():
        obj[key] = val
    return obj


def _add_pipe(store, part, routes):
    total = float(geometry.path_lengths(part.path)[-1])
    ends = [(p, s) for _b, _na, _nb, p, s in part.segments]
    pieces = [(1 + r, p, s) for r, (p, s) in enumerate(ends)]
    low, high = min((p for p, _ in ends), default=1), max((s for _, s in ends), default=1)
    # Stretches past the last connection hold fluid that stands still.
    pieces += [(0, p, s) for p, s in ((0, low), (high, 1))
               if (s - p) * total > 0.05 * part.mesh_radius]
    for row, p, s in pieces:
        path = routes.stretch(part, p, s)
        points, faces, along, ways = _tube(path, part.mesh_radius, part.shape.tree,
                                           (p < 1e-3, s > 1 - 1e-3))
        store.add(TUBE, points, faces, row=row, a=along, d=2 * part.mesh_radius,
                  c=float(row > 0), side=ways)


def _normals(verts, tris):
    a, b, c = (verts[tris[:, i]] for i in range(3))
    normals = np.zeros_like(verts)
    for i in range(3):
        np.add.at(normals, tris[:, i], np.cross(b - a, c - a))
    return normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)


def _welded(part):
    """(corners, triangles) of a part where corners that share a place are one, so a skin that moves away from it stays closed."""
    _, first, same = np.unique(np.round(part.shape.verts, 6), axis=0, return_index=True, return_inverse=True)
    return part.shape.verts[first], same.ravel()[part.shape.tris]


def _add_aura(store, part):
    """A skin around a part, a little larger than its mesh."""
    verts, tris = _welded(part)
    normals = _normals(verts, tris)
    size = float((part.shape.high - part.shape.low).min())
    # Straight up from a hard corner is not enough to clear the walls beside it.
    store.add(AURA, verts + normals * 0.05 * size, tris)


def _add_heat(store, part):
    """A glowing skin on a resistor, and shells that leave it one after the other."""
    verts, tris = _welded(part)
    normals, size = _normals(verts, tris), float((part.shape.high - part.shape.low).min())
    for shell in range(SHELLS + 1):
        store.add(HEAT, verts, tris, side=normals, b=shell, c=size)


def _add_charge(store, part):
    """A skin that covers a battery up to its charge."""
    verts, tris = part.shape.verts, part.shape.tris
    low, high = float(part.shape.low[2]), float(part.shape.high[2])
    if len(tris) < 6000:
        bm = bmesh.new()
        spots = [bm.verts.new(v) for v in verts]
        for tri in tris:
            try:
                bm.faces.new([spots[i] for i in tri])
            except ValueError:
                pass
        for z in np.linspace(low, high, SLICES + 1)[1:-1]:
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-7, plane_co=(0, 0, z),
                                   plane_no=(0, 0, 1))
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.verts.index_update()
        verts = np.array([v.co for v in bm.verts])
        tris = np.array([[v.index for v in f.verts] for f in bm.faces])
        bm.free()
    size = float((part.shape.high - part.shape.low).min())
    store.add(CHARGE, verts, tris, side=_normals(verts, tris) * 0.02 * size, b=low, c=max(high - low, 1e-9))


def _add_photons(store, part, fine, rng):
    """Seeds of light all over a panel, each with the way that its face looks."""
    shape, count = part.shape, int(PHOTONS * fine * MOST * 2)       # half of them look away from the light
    a, b, c = (shape.verts[shape.tris[:, i]] for i in range(3))
    normals = np.cross(b - a, c - a)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    at = np.cumsum(shape.areas) / shape.area
    pick = np.minimum(np.searchsorted(at, (np.arange(count) + rng.random(count)) / count), len(at) - 1)
    u, v = rng.random((2, count, 1))
    flip = u + v > 1
    u, v = np.where(flip, 1 - u, u), np.where(flip, 1 - v, v)
    wide = math.sqrt(components.widest(shape))
    store.add(PHOTON, a[pick] + u * (b - a)[pick] + v * (c - a)[pick], side=normals[pick],
              a=rng.random(count), d=rng.permutation(count) / count * MOST, c=wide, e=0.008 * wide)


def _add_ground(store, path, size):
    """The ground symbol: a lead down from a part, and three bars that get shorter."""
    top, end = path[1], path[-1]
    thick = 0.02 * size
    boxes = [((top + end) / 2, (thick, thick, (top - end)[2] / 2 + thick))]
    boxes += [(end - (0, 0, 0.16 * size * k), (size * wide, thick, thick)) for k, wide in enumerate((0.32, 0.2, 0.08))]
    corners = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    faces = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
    for middle, half in boxes:
        store.add(GROUND, middle + corners * half, faces)


def _add_arcs(store, path, radius):
    """Thin strands along a cable. Nodes bend them into lightning or waves."""
    total = float(geometry.path_lengths(path)[-1])
    rings = int(np.clip(total / max(0.6 * radius, 1e-9), 8, 400)) + 1
    centre, side, up, total = _frames(path, rings)
    t, around = np.linspace(0, 1, rings), np.arange(3) / 3 * 2 * math.pi
    step = total / (rings - 1)
    at = np.arange(rings * 3).reshape(rings, 3)
    after = np.roll(at, -1, axis=1)
    faces = np.stack((at[:-1], after[:-1], after[1:], at[1:]), -1).reshape(-1, 4)
    for strand in range(STRANDS):
        store.add(ARC, centre.repeat(3, 0), faces, side=side.repeat(3, 0),
                  up=up.repeat(3, 0), base=np.arange(rings).repeat(3), a=(t * total).repeat(3),
                  b=strand, c=np.tile(np.cos(around), rings), d=np.tile(np.sin(around), rings),
                  e=radius, f=t.repeat(3), g=max(9 * radius, 10 * step))


def _add_bubbles(store, points, faces, size, rng, count=160):
    """Seeds on the floor of a tank, each with the height of its own column."""
    tree = BVHTree.FromPolygons(points.tolist(), faces.tolist())
    low, high = points.min(0), points.max(0)
    seeds, tops = [], []
    for _ in range(count * 3):
        x, y = rng.uniform(low[:2], high[:2])
        hit = tree.ray_cast(Vector((x, y, low[2] - size)), Vector((0, 0, 1)))[0]
        if hit is None:
            continue
        roof = tree.ray_cast(hit + Vector((0, 0, 1e-4 * size)), Vector((0, 0, 1)))[0]
        if roof is not None and roof.z - hit.z > 0.05 * size:
            seeds.append(hit)
            tops.append(roof.z)
        if len(seeds) == count:
            break
    n = len(seeds)
    if n:
        store.add(BUBBLE, np.array(seeds), a=np.array(tops), b=rng.random(n),
                  c=size, d=np.arange(n) / n, e=size * rng.uniform(0.006, 0.02, n))


# ---- nodes

def _nodes(field, frames, rows, start, mats):
    body_mat, piece_mat, arc_mat, aura_mat, heat_mat, ground_mat, charge_mat, light_mat = (*mats, *[None] * 6)[:8]
    n = build.Nodes(mats[0].name.replace("Body", "Look"))
    link, m, vec, value, compare = n.link, n.math, n.vector, n.value, n.compare
    named, mix = n.named, n.mix
    source = n.node("NodeGroupInput").outputs[0]
    data = {key: named('FLOAT', f"look_{key}") for key in 'abcdefg'}
    a, b, c, d, e, f, g = (data[k] for k in 'abcdefg')
    side, up = named('FLOAT_VECTOR', "look_side"), named('FLOAT_VECTOR', "look_up")
    row, base = named('INT', "look_row"), named('INT', "look_base")
    position = n.node("GeometryNodeInputPosition").outputs[0]
    clock = n.node("GeometryNodeInputSceneTime")
    seconds = m('MULTIPLY', clock.outputs["Seconds"], value("speed", 1.0))
    frame = n.frame(clock.outputs["Frame"], frames, start)

    def sample(kind, what, index):
        s = n.node("GeometryNodeSampleIndex", data_type=kind, domain='POINT', clamp=True)
        link(source, s.inputs["Geometry"])
        link(what, build.socket(s.inputs, "Value"))
        link(index, build.socket(s.inputs, "Index"))
        return build.socket(s.outputs, "Value")

    spot = m('ADD', m('MULTIPLY', frame, rows), row)
    level, ride, drive, sign = (sample('FLOAT', x, spot) for x in (a, b, c, d))
    travel = m('MULTIPLY', ride, value("speed", 1.0))

    def only(kind):
        keep = n.node("GeometryNodeSeparateGeometry", domain='POINT')
        link(source, keep.inputs["Geometry"])
        link(compare('EQUAL', named('INT', "look_kind"), kind, 'INT'), keep.inputs["Selection"])
        return keep.outputs["Selection"]

    def switch(on, yes, no=None, kind='GEOMETRY'):
        s = n.node("GeometryNodeSwitch", input_type=kind)
        link(on, build.socket(s.inputs, "Switch"))
        for name, item in (("True", yes), ("False", no)):
            n.put(item, build.socket(s.inputs, name))
        return build.socket(s.outputs, "Output")

    def move(geo, where=None, offset=None):
        s = n.node("GeometryNodeSetPosition")
        link(geo, s.inputs["Geometry"])
        n.put(where, s.inputs["Position"])
        n.put(offset, s.inputs["Offset"])
        return s.outputs[0]

    def keep_attribute(geo, name, kind, what):
        s = n.node("GeometryNodeStoreNamedAttribute", data_type=kind, domain='POINT')
        link(geo, s.inputs["Geometry"])
        s.inputs["Name"].default_value = name
        n.put(what, build.socket(s.inputs, "Value"))
        return s.outputs[0]

    def noise(where, when):
        t = n.node("ShaderNodeTexNoise", noise_dimensions='4D')
        link(where, t.inputs["Vector"])
        link(when, t.inputs["W"])
        t.inputs["Scale"].default_value = 1.0
        t.inputs["Detail"].default_value = 1.0
        return t.outputs

    # The calculated colour comes from the nearest point of the network object.
    info = n.node("GeometryNodeObjectInfo", transform_space='RELATIVE')
    info.inputs["Object"].default_value = field
    near = n.node("GeometryNodeSampleNearest", domain='POINT')
    link(info.outputs["Geometry"], near.inputs["Geometry"])
    pick = n.node("GeometryNodeSampleIndex", data_type='FLOAT_COLOR', domain='POINT')
    link(info.outputs["Geometry"], pick.inputs["Geometry"])
    link(named('FLOAT_COLOR', "flow_color"), build.socket(pick.inputs, "Value"))
    link(near.outputs[0], build.socket(pick.inputs, "Index"))
    tint = n.node("FunctionNodeInputColor")
    tint.name = "tint_color"
    color = mix(value("tint", 0.0), build.socket(pick.outputs, "Value"), tint.outputs[0], 'RGBA')
    paler = value("pale", 0.3)
    pale = mix(paler, color, (1, 1, 1, 1), 'RGBA')
    contents, movers = n.integer("contents"), n.integer("movers")

    def is_(what, options, name):
        return compare('EQUAL', what, options.index(name), 'INT')

    # Moving pieces: slide each seed along its route.
    at = m('MULTIPLY', m('FRACT', m('ADD', a, m('DIVIDE', travel, n.part(side, 0)))), STEPS - 1.001)
    lower = m('FLOOR', at)
    share = m('SUBTRACT', at, lower)
    one = m('ADD', base, lower)
    two = m('ADD', one, 1)
    here, there = sample('FLOAT_VECTOR', position, one), sample('FLOAT_VECTOR', position, two)
    where = mix(share, here, there, 'VECTOR')
    for direction, amount in ((side, b), (up, c)):
        across = mix(share, sample('FLOAT_VECTOR', direction, one),
                     sample('FLOAT_VECTOR', direction, two), 'VECTOR')
        where = vec('ADD', where, vec('SCALE', across, amount))
    heading = vec('SCALE', vec('SUBTRACT', there, here), sign)
    # Positions are set last, so these are read from the seeds before they move.
    seeds = keep_attribute(only(MOVER), "look_way", 'FLOAT_VECTOR', heading)
    seeds = keep_attribute(seeds, "look_drive", 'FLOAT', drive)
    seeds = keep_attribute(move(seeds, where), "flow_color", 'FLOAT_COLOR', pale)
    going = named('FLOAT', "look_drive")
    radius = m('MULTIPLY', e, value("size", 1.0))
    live = n.both(compare('GREATER_THAN', going, 0.002), compare('LESS_THAN', d, value("amount", 1.0)))
    streak = is_(movers, MOVERS, 'STREAKS')
    long_ = m('ADD', 1.0, m('MULTIPLY', going, value("length", 3.0)))
    scale = switch(streak, n.join_xyz(1.0, 1.0, long_), n.join_xyz(1.0, 1.0, 1.0), 'VECTOR')
    ball = n.primitive("GeometryNodeMeshIcoSphere", piece_mat, Radius=1.0, Subdivisions=2)
    round_ball = n.primitive("GeometryNodeMeshIcoSphere", piece_mat, smooth=True, Radius=1.0,
                             Subdivisions=2)
    cube = n.primitive("GeometryNodeMeshCube", piece_mat, Size=(1.7, 1.7, 1.7))
    arrow = n.primitive("GeometryNodeMeshCone", piece_mat, Vertices=10,
                        **{"Radius Bottom": 1.0, "Depth": 2.6})
    piece = switch(is_(movers, MOVERS, 'ARROWS'), arrow, ball)
    piece = switch(is_(movers, MOVERS, 'BLOCKS'), cube, piece)
    piece = switch(is_(movers, MOVERS, 'BUBBLES'), round_ball, piece)
    align = n.node("FunctionNodeAlignRotationToVector", axis='Z')
    link(named('FLOAT_VECTOR', "look_way"), align.inputs["Vector"])
    still = n.node("FunctionNodeEulerToRotation").outputs[0]
    turn = switch(is_(movers, MOVERS, 'BLOCKS'), still, align.outputs[0], 'ROTATION')
    moving = n.instances(seeds, piece, vec('SCALE', scale, radius), live, turn)
    moving = switch(n.both(compare('GREATER_THAN', movers, 0, 'INT'),
                           compare('LESS_THAN', movers, MOVERS.index('LIGHTNING'), 'INT')), moving)

    # Points inside the parts, as dots or blocks.
    height = n.part(position, 2)
    shown = m('MINIMUM', m('MAXIMUM', m('ADD', m('DIVIDE', m('SUBTRACT', level, height), c), 0.5),
                           0.0), 1.0)
    inside = keep_attribute(only(CONTENT), "look_shown", 'FLOAT', shown)
    inside = keep_attribute(inside, "flow_color", 'FLOAT_COLOR', color)
    shown = named('FLOAT', "look_shown")
    swirl = vec('SCALE', vec('SUBTRACT', noise(vec('SCALE', position, m('DIVIDE', 0.4, c)),
                                               m('MULTIPLY', seconds, 0.4))["Color"],
                             (0.5, 0.5, 0.5)), m('MULTIPLY', m('MULTIPLY', c, 3.0),
                                                 value("drift", 0.3)))
    dots = move(inside, offset=vec('ADD', side, vec('SCALE', swirl, b)))
    dot = m('MULTIPLY', m('MULTIPLY', e, shown), value("dot_size", 1.0))
    dots = n.instances(dots, ball, n.join_xyz(dot, dot, dot), compare('GREATER_THAN', dot, 1e-6))
    # A block that is partly full keeps its floor and loses height.
    drop = m('MULTIPLY', m('MULTIPLY', c, m('SUBTRACT', shown, 1.0)), 0.5)
    blocks = move(inside, offset=n.join_xyz(0.0, 0.0, drop))
    unit = n.primitive("GeometryNodeMeshCube", piece_mat, Size=(0.86, 0.86, 0.86))
    chance = n.node("FunctionNodeRandomValue", data_type='FLOAT')
    pale_some = m('MULTIPLY', build.socket(chance.outputs, "Value"), m('MULTIPLY', paler, 0.8))
    blocks = keep_attribute(blocks, "flow_color", 'FLOAT_COLOR',
                            mix(pale_some, named('FLOAT_COLOR', "flow_color"), (1, 1, 1, 1), 'RGBA'))
    blocks = n.instances(blocks, unit, vec('SCALE', n.join_xyz(1.0, 1.0, shown), c),
                         n.both(compare('GREATER_THAN', shown, 0.02), compare('GREATER_THAN', b, 0.5)))

    # Liquid: cut each tank's body off at a moving surface.
    share = m('MINIMUM', m('DIVIDE', m('SUBTRACT', level, b), m('MULTIPLY', c, 0.1)), 1.0)
    rough = noise(vec('SCALE', position, m('DIVIDE', 3.5, c)), m('MULTIPLY', seconds, 0.7))[0]
    height_ = m('MULTIPLY', m('SUBTRACT', rough, 0.5), m('MULTIPLY', m('MULTIPLY', c, 0.22),
                                                          value("waves", 0.3)))
    height_ = m('MULTIPLY', height_, m('MULTIPLY', m('MAXIMUM', share, 0.0),
                                       m('ADD', 0.35, m('MULTIPLY', drive, 0.65))))
    # Full and empty tanks still need a cutter with some thickness.
    top = m('MAXIMUM', m('ADD', m('MINIMUM', level, d), height_), m('SUBTRACT', b, m('MULTIPLY', c, 0.004)))
    x, y = n.part(position, 0), n.part(position, 1)
    lid = switch(compare('GREATER_THAN', a, 0.5), n.join_xyz(x, y, top), position, 'VECTOR')
    cut = n.node("GeometryNodeMeshBoolean", operation='INTERSECT', solver='MANIFOLD')
    link(only(TANK), cut.inputs[1])
    link(move(only(CUTTER), lid), cut.inputs[1])
    phase = m('DIVIDE', m('SUBTRACT', a, travel), m('MULTIPLY', d, value("pulse_spacing", 4.0)))
    beat = m('POWER', m('ADD', 0.5, m('MULTIPLY', m('COSINE', m('MULTIPLY', phase, 2 * math.pi)), 0.5)),
             4.0)
    active = m('MULTIPLY', c, compare('GREATER_THAN', drive, 0.002))
    tubes = keep_attribute(only(TUBE), "flow_phase", 'FLOAT', phase)
    tubes = keep_attribute(tubes, "flow_mask", 'FLOAT', active)
    tubes = move(tubes, offset=vec('SCALE', side, m('MULTIPLY', m('MULTIPLY', beat, active),
                                                     value("swell", 0.0))))
    liquid = n.join(cut.outputs[0], only(SOLID), tubes)
    liquid = keep_attribute(liquid, "flow_color", 'FLOAT_COLOR', color)
    liquid = keep_attribute(liquid, "flow_time", 'FLOAT', seconds)
    liquid = n.paint(liquid, body_mat)

    # Bubbles rise in their own column up to the surface.
    roof = m('MINIMUM', level, a)
    tall = m('SUBTRACT', roof, height)
    pace = m('MULTIPLY', seconds, m('MULTIPLY', m('ADD', 0.5, b), 0.22))
    rise = m('FRACT', m('ADD', b, pace))
    sway = m('MULTIPLY', m('SINE', m('ADD', m('MULTIPLY', seconds, 3.0), m('MULTIPLY', b, 40.0))),
             m('MULTIPLY', c, 0.006))
    bubbles = keep_attribute(only(BUBBLE), "look_shown", 'FLOAT', m('DIVIDE', tall, c))
    bubbles = keep_attribute(bubbles, "look_drive", 'FLOAT', rise)
    bubbles = move(bubbles, offset=n.join_xyz(sway, 0.0, m('MULTIPLY', rise, tall)))
    bubbles = keep_attribute(bubbles, "flow_color", 'FLOAT_COLOR', mix(0.55, color, (1, 1, 1, 1), 'RGBA'))
    grown = m('MULTIPLY', e, m('ADD', 0.6, m('MULTIPLY', named('FLOAT', "look_drive"), 0.6)))
    bubbles = n.instances(bubbles, round_ball, n.join_xyz(grown, grown, grown),
                          n.both(compare('GREATER_THAN', shown, 0.03),
                                 compare('LESS_THAN', d, m('MAXIMUM', m('MULTIPLY', value("bubbles", 0.0), is_(contents, CONTENTS, 'LIQUID')), sample('FLOAT', e, spot)))))

    def chance_of(what, seed, low, high, kind='FLOAT'):
        node = n.node("FunctionNodeRandomValue", data_type=kind)
        for key, item in (("Min", low), ("Max", high), ("ID", what), ("Seed", seed)):
            n.put(item, build.socket(node.inputs, key))
        return build.socket(node.outputs, "Value")

    def arcs():
        """Strands that jump about as lightning, or swing as waves."""
        reach = m('MULTIPLY', e, value("reach", 1.0))
        flash = m('FLOOR', m('MULTIPLY', seconds, 12.0))
        strand = m('ADD', m('MULTIPLY', row, STRANDS), b)
        seed = m('ADD', m('MULTIPLY', flash, 7.0), m('MULTIPLY', strand, 131.0))
        corner = m('FLOOR', m('DIVIDE', base, JAG))
        jump = mix(m('FRACT', m('DIVIDE', base, JAG)), *(
            chance_of(m('ADD', corner, k), seed, (-1, -1, -1), (1, 1, 1), 'FLOAT_VECTOR')
            for k in (0, 1)), 'VECTOR')
        turn_ = m('ADD', m('DIVIDE', m('SUBTRACT', a, travel), g), m('DIVIDE', b, STRANDS))
        swing = n.join_xyz(m('SINE', m('MULTIPLY', turn_, 2 * math.pi)), 0.0, 0.0)
        bend = switch(is_(movers, MOVERS, 'WAVES'), swing, jump, 'VECTOR')
        # Both ends stay on the cable.
        calm = m('MINIMUM', m('MULTIPLY', m('MULTIPLY', f, m('SUBTRACT', 1.0, f)), 14.0), 1.0)
        bend = vec('SCALE', bend, m('MULTIPLY', reach, calm))
        thick = m('MULTIPLY', m('MULTIPLY', e, 0.09), value("size", 1.0))
        out = [m('ADD', n.part(bend, k), m('MULTIPLY', x, thick)) for k, x in ((0, c), (1, d))]
        offset = vec('ADD', vec('SCALE', side, out[0]), vec('SCALE', up, out[1]))
        # Lightning goes out now and then, more often with less current.
        lit = m('LESS_THAN', chance_of(strand, flash, 0.0, 1.0),
                m('ADD', 0.35, m('MULTIPLY', drive, 0.6)))
        lit = m('MAXIMUM', lit, is_(movers, MOVERS, 'WAVES'))
        on = n.both(compare('GREATER_THAN', m('MULTIPLY', lit, drive), 0.002),
                    compare('LESS_THAN', b, value("amount", 1.0)))
        drawn = keep_attribute(only(ARC), "look_on", 'FLOAT', on)
        drawn = keep_attribute(move(drawn, offset=offset), "flow_color", 'FLOAT_COLOR',
                               mix(m('MULTIPLY', paler, 1.5), color, (1, 1, 1, 1), 'RGBA'))
        some = n.node("GeometryNodeSeparateGeometry", domain='POINT')
        link(drawn, some.inputs["Geometry"])
        link(compare('GREATER_THAN', named('FLOAT', "look_on"), 0.5), some.inputs["Selection"])
        return switch(compare('GREATER_EQUAL', movers, MOVERS.index('LIGHTNING'), 'INT'),
                      n.paint(some.outputs["Selection"], arc_mat))

    def aura():
        """A glow around every machine, stronger with more current through it."""
        skin = keep_attribute(only(AURA), "flow_color", 'FLOAT_COLOR', color)
        beat_ = m('ADD', 0.85, m('MULTIPLY', m('SINE', m('MULTIPLY', seconds, 5.0)), 0.15))
        skin = keep_attribute(skin, "flow_mask", 'FLOAT', m('MULTIPLY', drive, beat_))
        return switch(compare('GREATER_THAN', value("aura", 0.0), 0.001), n.paint(skin, aura_mat))

    def heat():
        """The glow of hot resistors, with shells that grow, rise and fade away."""
        warm = m('MULTIPLY', sign, value("heat", 1.0))
        wave = m('FRACT', m('ADD', m('MULTIPLY', seconds, 0.55), m('DIVIDE', b, SHELLS)))
        outer = compare('GREATER_THAN', b, 0.5)
        gone = m('MULTIPLY', wave, outer)
        out = m('MULTIPLY', c, m('ADD', 0.02, m('MULTIPLY', gone, m('ADD', 0.25, m('MULTIPLY', warm, 0.35)))))
        up_ = n.join_xyz(0.0, 0.0, m('MULTIPLY', c, m('MULTIPLY', m('MULTIPLY', gone, gone), 0.5)))
        left = m('POWER', m('SUBTRACT', 1.0, gone), 1.5)
        skin = keep_attribute(only(HEAT), "flow_warm", 'FLOAT', warm)
        skin = keep_attribute(skin, "flow_shell", 'FLOAT', outer)
        skin = keep_attribute(skin, "flow_mask", 'FLOAT', m('MULTIPLY', left, m('MINIMUM', warm, 1.0)))
        some = n.node("GeometryNodeSeparateGeometry", domain='POINT')
        link(move(skin, offset=vec('ADD', vec('SCALE', side, out), up_)), some.inputs["Geometry"])
        link(compare('GREATER_THAN', named('FLOAT', "flow_warm"), 0.04), some.inputs["Selection"])
        return n.paint(some.outputs["Selection"], heat_mat)

    def charge():
        """A skin that rises and falls with the charge, and goes from red over yellow to green."""
        fill, change = sample('FLOAT', e, spot), sample('FLOAT', f, spot)
        tones = mix(m('MINIMUM', m('MULTIPLY', fill, 2.0), 1.0), (0.9, 0.02, 0.01, 1), (1.0, 0.55, 0.02, 1), 'RGBA')
        tones = mix(m('MINIMUM', m('MAXIMUM', m('SUBTRACT', m('MULTIPLY', fill, 2.0), 1.0), 0.0), 1.0), tones,
                    (0.03, 0.85, 0.12, 1), 'RGBA')
        skin = keep_attribute(only(CHARGE), "flow_color", 'FLOAT_COLOR', tones)
        out = vec('ADD', position, side)
        top_ = m('ADD', b, m('MULTIPLY', c, fill))
        skin = keep_attribute(skin, "flow_mask", 'FLOAT', m('ABSOLUTE', change))
        skin = keep_attribute(skin, "flow_phase", 'FLOAT', m('SUBTRACT', m('MULTIPLY', m(
            'DIVIDE', m('SUBTRACT', m('MINIMUM', height, top_), b), c), 3.0), m('MULTIPLY', seconds, m('SIGN', change))))
        skin = keep_attribute(skin, "look_on", 'FLOAT', fill)
        skin = move(skin, n.join_xyz(n.part(out, 0), n.part(out, 1), m('MINIMUM', n.part(out, 2), top_)))
        some = n.node("GeometryNodeSeparateGeometry", domain='POINT')
        link(skin, some.inputs["Geometry"])
        link(compare('GREATER_THAN', named('FLOAT', "look_on"), 0.002), some.inputs["Selection"])
        return switch(compare('GREATER_THAN', n.integer("charge"), 0, 'INT'), n.paint(some.outputs["Selection"], charge_mat))

    def photons():
        """Pieces of light that rain on a panel. No more of them than it can use."""
        got, angle, up_ = (sample('FLOAT', x, spot) for x in (g, b, d))
        way = n.join_xyz(m('MULTIPLY', m('COSINE', up_), m('COSINE', angle)),
                         m('MULTIPLY', m('COSINE', up_), m('SINE', angle)), m('SINE', up_))
        there = m('ADD', m('MULTIPLY', frame, rows), base)
        quaternion = n.node("FunctionNodeQuaternionToRotation")
        for name, item in zip("WXYZ", (d, e, f, g)):
            link(sample('FLOAT', item, there), quaternion.inputs[name])

        def turned(what):
            r = n.node("FunctionNodeRotateVector")
            link(what, r.inputs["Vector"])
            link(quaternion.outputs[0], r.inputs["Rotation"])
            return r.outputs[0]

        shift = n.join_xyz(*(sample('FLOAT', item, there) for item in (a, b, c)))
        dot_ = n.node("ShaderNodeVectorMath", operation='DOT_PRODUCT')
        link(turned(side), dot_.inputs[0])
        link(way, dot_.inputs[1])
        facing = dot_.outputs["Value"]
        time = m('FRACT', m('ADD', a, m('MULTIPLY', seconds, 0.8)))
        lit = n.both(compare('GREATER_THAN', facing, 0.03),
                     compare('LESS_THAN', d, m('MULTIPLY', m('MINIMUM', got, 1.0), value("photons", 1.0))))
        seeds = keep_attribute(only(PHOTON), "look_way", 'FLOAT_VECTOR', way)
        seeds = keep_attribute(seeds, "look_on", 'FLOAT', lit)
        seeds = keep_attribute(seeds, "flow_mask", 'FLOAT', time)
        away = m('MULTIPLY', m('SUBTRACT', 1.0, time), m('MULTIPLY', c, 0.8))
        seeds = move(seeds, vec('ADD', vec('ADD', turned(position), shift), vec('SCALE', way, away)))
        ray = n.primitive("GeometryNodeMeshIcoSphere", light_mat, Radius=1.0, Subdivisions=2)
        toward = n.node("FunctionNodeAlignRotationToVector", axis='Z')
        link(named('FLOAT_VECTOR', "look_way"), toward.inputs["Vector"])
        grow = m('MINIMUM', m('MULTIPLY', named('FLOAT', "flow_mask"), 5.0), 1.0)
        return n.instances(seeds, ray, vec('SCALE', n.join_xyz(1.0, 1.0, 5.0), m('MULTIPLY', e, grow)),
                           compare('GREATER_THAN', named('FLOAT', "look_on"), 0.5), toward.outputs[0])

    inner = switch(is_(contents, CONTENTS, 'DOTS'), dots)
    inner = switch(is_(contents, CONTENTS, 'BLOCKS'), blocks, inner)
    inner = n.join(switch(is_(contents, CONTENTS, 'LIQUID'), liquid, inner), bubbles)       # gas shows in every style
    if arc_mat:
        inner = n.join(inner, arcs(), aura(), heat(), n.paint(only(GROUND), ground_mat), charge(), photons())
    link(n.join(inner, moving), n.node("NodeGroupOutput").inputs[0])
    return n.tree


def _material(name, kind):
    """Shiny, glowing and see-through material. Its look comes from named value nodes."""
    mat = bpy.data.materials.new(name)
    if not mat.node_tree:
        mat.use_nodes = True
    pieces, aura = kind in {'PIECES', 'ARCS'}, kind == 'AURA'
    n = build.Nodes(tree=mat.node_tree)
    if kind in {'CHARGE', 'PHOTON'}:
        _glowing(n, mat, kind)
        return mat
    if kind == 'GROUND':
        skin = n.node("ShaderNodeBsdfPrincipled")
        skin.inputs["Base Color"].default_value = skin.inputs["Emission Color"].default_value = (0.9, 0.5, 0.06, 1)
        skin.inputs["Emission Strength"].default_value = 0.35
        skin.inputs["Roughness"].default_value = 0.4
        n.link(skin.outputs[0], n.node("ShaderNodeOutputMaterial").inputs["Surface"])
        return mat
    link, m, value = n.link, n.math, n.value

    def attribute(key, where='GEOMETRY'):
        return n.node("ShaderNodeAttribute", attribute_type=where, attribute_name=key)

    color = attribute("flow_color", 'INSTANCER' if kind == 'PIECES' else 'GEOMETRY').outputs["Color"]
    skin = n.node("ShaderNodeBsdfPrincipled")
    link(m('SUBTRACT', 1.0, value("gloss", 0.8)), skin.inputs["Roughness"])
    edge = n.node("ShaderNodeLayerWeight")
    edge.inputs["Blend"].default_value = 0.4
    facing = edge.outputs["Facing"]
    if kind == 'HEAT':
        # From a dull red over orange to almost white, as metal does.
        warm, shell = attribute("flow_warm").outputs["Fac"], attribute("flow_shell").outputs["Fac"]
        mask = attribute("flow_mask").outputs["Fac"]
        color = n.mix(m('MINIMUM', m('MULTIPLY', warm, 1.4), 1.0), (0.55, 0.012, 0.0, 1), (1.0, 0.16, 0.01, 1), 'RGBA')
        color = n.mix(m('MINIMUM', m('MAXIMUM', m('SUBTRACT', m('MULTIPLY', warm, 1.6), 0.9), 0.0), 1.0),
                      color, (1.0, 0.62, 0.25, 1), 'RGBA')
        rim = m('MULTIPLY', m('ADD', m('POWER', facing, 2.0), 0.1), 0.6)
        alpha = m('MINIMUM', m('MULTIPLY', mask, n.mix(shell, 0.85, rim, 'FLOAT')), 1.0)
        glow = m('ADD', 0.8, m('MULTIPLY', warm, 3.5))
        mat.surface_render_method = 'BLENDED'
        mat.use_transparency_overlap = True
        link(color, skin.inputs["Base Color"])
    elif aura:
        # Bright where the skin turns away, so the part itself stays easy to see.
        mask = attribute("flow_mask").outputs["Fac"]
        glow = m('MULTIPLY', mask, value("aura", 0.0))
        alpha = m('MINIMUM', m('MULTIPLY', m('ADD', m('POWER', facing, 3.0), 0.02), glow), 0.5)          # never more, or a flat side seen from low down hides the part
        glow = m('ADD', 1.0, m('MULTIPLY', glow, 2.0))
        mat.surface_render_method = 'BLENDED'       # smooth, where dithering shows grain
        mat.use_transparency_overlap = False
        link(color, skin.inputs["Base Color"])
    elif pieces:
        # Soft pieces fade out toward their edge, like a puff.
        soft = m('POWER', m('SUBTRACT', 1.0, facing), 2.0)
        fade = n.mix(value("softness", 0.0), 1.0, soft, 'FLOAT')
        alpha = m('MULTIPLY', value("piece_opacity", 1.0), fade)
        glow = value("piece_glow", 1.0)
        link(color, skin.inputs["Base Color"])
    else:
        phase, mask = attribute("flow_phase").outputs["Fac"], attribute("flow_mask").outputs["Fac"]
        wave = m('COSINE', m('MULTIPLY', phase, 2 * math.pi))
        beat = m('POWER', m('ADD', 0.5, m('MULTIPLY', wave, 0.5)), 4.0)
        beat = m('MULTIPLY', m('MULTIPLY', beat, mask), value("pulse", 0.0))
        upward = n.part(n.node("ShaderNodeNewGeometry").outputs["Normal"], 2)
        foam = m('MULTIPLY', m('GREATER_THAN', upward, 0.75), value("foam", 0.0))
        foam = m('MULTIPLY', foam, m('SUBTRACT', 1.0, mask))
        base = n.mix(m('MULTIPLY', foam, 0.6), color, (1, 1, 1, 1), 'RGBA')
        base = n.mix(m('MULTIPLY', beat, 0.5), base, (1, 1, 1, 1), 'RGBA')
        link(base, skin.inputs["Base Color"])
        color = base
        alpha = m('MINIMUM', m('ADD', m('ADD', value("opacity", 0.6), m('MULTIPLY', facing, 0.25)),
                               m('MULTIPLY', beat, 0.6)), 1.0)
        glow = m('ADD', value("glow", 0.3), m('MULTIPLY', beat, 2.5))
        ripple = n.node("ShaderNodeTexNoise", noise_dimensions='4D')
        ripple.inputs["Scale"].default_value = 5.0
        link(n.node("ShaderNodeNewGeometry").outputs["Position"], ripple.inputs["Vector"])
        link(attribute("flow_time").outputs["Fac"], ripple.inputs["W"])
        bump = n.node("ShaderNodeBump")
        link(ripple.outputs[0], bump.inputs["Height"])
        link(m('MULTIPLY', value("waves", 0.3), 0.35), bump.inputs["Strength"])
        link(bump.outputs[0], skin.inputs["Normal"])
    link(alpha, skin.inputs["Alpha"])
    link(color, skin.inputs["Emission Color"])
    link(glow, skin.inputs["Emission Strength"])
    link(skin.outputs[0], n.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return mat


def _glowing(n, mat, kind):
    """The skin that shows a charge, with bands that climb or sink, and the pieces of light."""
    link, m = n.link, n.math

    def attribute(key, where='GEOMETRY'):
        return n.node("ShaderNodeAttribute", attribute_type=where, attribute_name=key).outputs

    skin = n.node("ShaderNodeEmission")
    clear, blend_ = n.node("ShaderNodeBsdfTransparent"), n.node("ShaderNodeMixShader")
    if kind == 'PHOTON':
        color, alpha = (1.0, 0.5, 0.04, 1.0), m('ADD', 0.35, m('MULTIPLY', attribute("flow_mask", 'INSTANCER')["Fac"], 0.65))
        skin.inputs["Color"].default_value = color
        skin.inputs["Strength"].default_value = 3.0
    else:
        wave = m('COSINE', m('MULTIPLY', attribute("flow_phase")["Fac"], 2 * math.pi))
        beat = m('MULTIPLY', m('POWER', m('ADD', 0.5, m('MULTIPLY', wave, 0.5)), 3.0), attribute("flow_mask")["Fac"])
        link(n.mix(m('MULTIPLY', beat, 0.25), attribute("flow_color")["Color"], (1, 1, 1, 1), 'RGBA'), skin.inputs["Color"])
        link(m('ADD', 0.9, m('MULTIPLY', beat, 0.6)), skin.inputs["Strength"])
        alpha = m('MINIMUM', m('ADD', 0.5, m('MULTIPLY', beat, 0.5)), 1.0)
    mat.surface_render_method = 'BLENDED'
    mat.use_transparency_overlap = False
    link(alpha, blend_.inputs[0])
    link(clear.outputs[0], blend_.inputs[1])
    link(skin.outputs[0], blend_.inputs[2])
    link(blend_.outputs[0], n.node("ShaderNodeOutputMaterial").inputs["Surface"])


# ---- settings

_filling = False


def apply(obj, look, show_contents=True, show_movers=True):
    """Write the settings into the nodes. Nothing is calculated again."""
    if obj is None or obj.get('flow_kind') != 'LOOK':
        return
    trees = [mod.node_group for mod in obj.modifiers if mod.type == 'NODES' and mod.node_group]
    trees += [mat.node_tree for mat in obj.data.materials if mat]
    whole = {'contents': CONTENTS.index(look.contents) if show_contents else 0,
             'movers': MOVERS.index(look.movers) if show_movers else 0,
             'charge': int(look.id_data.flow_net.charge_model)}
    # Signals are told apart by their color, so nothing may tint or bleach it.
    signals = obj.get('flow_unit_type') == 'ELECTRIC' and look.id_data.flow_net.electric_color == 'SIGNAL'
    numbers = {**{key: getattr(look, key) for key in DEFAULTS}, 'pale': 0.3}
    if signals:
        numbers.update(pale=0.04, tint=0.0, piece_glow=min(look.piece_glow, 0.6), glow=min(look.glow, 0.4))
    for tree in trees:
        for node in tree.nodes:
            key = node.label
            if key in whole:
                node.integer = whole[key]
            elif key == "tint_color" or node.name == "tint_color":
                node.value = (*look.tint_color, 1.0)
            elif key in numbers and node.type == 'VALUE':
                node.outputs[0].default_value = numbers[key]


def values(look):
    """The settings of a look as plain data."""
    out = {}
    for key, usual in DEFAULTS.items():
        val = getattr(look, key)
        out[key] = [round(x, 4) for x in val] if isinstance(usual, tuple) else \
            round(val, 4) if isinstance(usual, float) else val
    return out


def assign(look, settings):
    """Set a whole look. Settings that are missing go back to their defaults."""
    global _filling
    _filling = True
    try:
        for key, usual in DEFAULTS.items():
            try:
                setattr(look, key, settings.get(key, usual))
            except (TypeError, ValueError):
                setattr(look, key, usual)       # a damaged or newer style file
    finally:
        _filling = False
    show(look.id_data.flow_net)


def show(net):
    """Bring the looks of a scene up to date, but only once while a whole look is being set."""
    if _filling:
        return
    for result, now in ((net.fluid_carriers, net.look), (net.electric_carriers, net.power_look)):
        apply(result, now, net.show_field, net.show_particles)
    from . import live
    if clock.own(net.id_data):
        live.repaint(net.id_data)


def differs(look, settings):
    """Whether the user changed something since picking a style."""
    now = values(look)
    for key, usual in DEFAULTS.items():
        want = settings.get(key, usual)
        if isinstance(usual, str):
            if now[key] != want:
                return True
        elif not np.allclose(now[key], want, atol=1e-3):
            return True
    return False


def surprise(rng, domain='FLUID'):
    """A made-up look: a ready-made one with its numbers shaken, sometimes in a new color."""
    ready = READY[domain]
    name = rng.choice(list(ready))
    out = {**DEFAULTS, **ready[name]}
    out['movers'] = rng.choice([out['movers'], *(MOVERS if domain == 'ELECTRIC' else MOVERS[:5])])
    if out['contents'] == 'NONE' and out['movers'] == 'NONE':
        out['movers'] = 'STREAKS'
    for key, usual in DEFAULTS.items():
        if isinstance(usual, float) and key not in {'tint', 'piece_opacity', 'opacity'}:
            out[key] *= rng.uniform(0.5, 1.8)
    for key in ('waves', 'bubbles', 'foam', 'pulse') if domain == 'FLUID' else ('pulse', 'aura'):
        out[key] += max(0.0, rng.uniform(-0.6, 0.6))
    for key, most in {'amount': float(MOST), 'size': 5.0, 'waves': 2.0, 'drift': 2.0, 'pulse': 3.0, 'swell': 0.4,
                      'gloss': 1.0, 'bubbles': 1.0, 'foam': 1.0, 'softness': 1.0,
                      'reach': 4.0, 'aura': 3.0}.items():
        out[key] = min(out[key], most)
    if rng.random() < 0.6:
        out['tint'] = rng.uniform(0.6, 1.0)
        out['tint_color'] = colorsys.hsv_to_rgb(rng.random(), rng.uniform(0.6, 0.95), 0.9)
    return f"Surprise ({name})", out
