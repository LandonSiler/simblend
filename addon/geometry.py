# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure part meshes and find where they touch. World space, Blender units."""
import math

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import voxel


class Shape:
    """World-space copy of one object's evaluated mesh."""

    def __init__(self, obj, depsgraph):
        ev = obj.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        try:
            count = len(mesh.vertices) if mesh else 0
            if not count or not mesh.polygons:
                raise ValueError(f"{obj.name} has no faces")
            mesh.calc_loop_triangles()
            co = np.empty(count * 3, np.float32)
            mesh.vertices.foreach_get("co", co)
            tris = np.empty(len(mesh.loop_triangles) * 3, np.int32)
            mesh.loop_triangles.foreach_get("vertices", tris)
        finally:
            ev.to_mesh_clear()
        world = np.array(obj.matrix_world)
        self.name = obj.name
        self.verts = co.reshape(-1, 3).astype(float) @ world[:3, :3].T + world[:3, 3]
        # Join vertices in the same place, so separately made caps close the mesh.
        size = max(float(np.ptp(self.verts, axis=0).max()), 1e-9)
        _, first, same = np.unique(np.round(self.verts / (size * 1e-6)), axis=0,
                                   return_index=True, return_inverse=True)
        self.verts = self.verts[first]
        tris = same.ravel()[tris.reshape(-1, 3)]
        self.tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2])
                         & (tris[:, 2] != tris[:, 0])]
        count = len(self.verts)
        self._measure()
        self.low, self.high = self.verts.min(axis=0), self.verts.max(axis=0)
        self.centre = (self.low + self.high) / 2
        self.tree = BVHTree.FromPolygons(self.verts.tolist(), self.tris.tolist())
        rng = np.random.default_rng(1)
        a, b, c = (self.verts[self.tris[:, k]] for k in range(3))
        pick = rng.choice(len(self.tris), 900, p=self.areas / self.area)
        u, v = rng.random((2, 900, 1))
        flip = u + v > 1
        u, v = np.where(flip, 1 - u, u), np.where(flip, 1 - v, v)
        some = self.verts[np.linspace(0, count - 1, min(count, 500)).astype(int)]
        self.points = np.vstack((a[pick] + u * (b - a)[pick] + v * (c - a)[pick], some))

    def _measure(self):
        a, b, c = (self.verts[self.tris[:, k]] for k in range(3))
        cross = np.cross(b - a, c - a)
        self.areas = np.linalg.norm(cross, axis=1) / 2
        self.area = float(self.areas.sum())
        if self.area <= 0:
            raise ValueError(f"{self.name} has no surface")
        mid = self.verts.mean(axis=0)
        self.signed = np.einsum('ij,ij->i', a - mid, np.cross(b - mid, c - mid)) / 6
        self.volume = abs(float(self.signed.sum()))
        edges = np.sort(self.tris[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
        _, uses = np.unique(edges, axis=0, return_counts=True)
        self.closed = bool((uses == 2).all())

    def inside(self, point):
        start = Vector(point) + Vector((1.3e-5, 2.1e-5, 0))
        hits = 0
        for _ in range(64):
            loc = self.tree.ray_cast(start, Vector((0, 0, 1)))[0]
            if loc is None:
                break
            hits += 1
            start = loc + Vector((0, 0, 1e-5))
        return hits % 2 == 1

    def cavity(self):
        """Volume, z range and mesh of the inside. Handles a separate inner wall."""
        label = np.arange(len(self.verts))
        while True:
            low = label[self.tris].min(axis=1)
            new = label.copy()
            for k in range(3):
                np.minimum.at(new, self.tris[:, k], low)
            if (new == label).all():
                break
            label = new
        owner = label[self.tris[:, 0]]
        shells = sorted(((abs(float(self.signed[owner == s].sum())), s)
                         for s in np.unique(owner)), reverse=True)
        volume, chosen = self.volume, None
        if len(shells) > 1 and shells[1][0] > 0.3 * shells[0][0]:
            outer, inner = (self.verts[self.tris[owner == s[1]].ravel()] for s in shells[:2])
            if (inner.min(0) >= outer.min(0)).all() and (inner.max(0) <= outer.max(0)).all():
                volume, chosen = shells[1]
        tris = self.tris if chosen is None else self.tris[owner == chosen]
        used = self.verts[tris.ravel()]
        return volume, used.min(axis=0), used.max(axis=0), tris

    def fill_points(self, resolution=9):
        """Points spread through the inside, for showing a level."""
        _, low, high, tris = self.cavity()
        spacing = float((high - low).max()) / resolution
        dims = np.maximum(np.ceil((high - low) / spacing - 1e-6).astype(int) + 2, 3)
        origin = (low + high) / 2 - spacing * (dims - 1) / 2
        tree = BVHTree.FromPolygons(self.verts.tolist(), tris.tolist())
        mask, _ = voxel.fill(tree, origin, spacing, dims, (low, high))
        cells = np.argwhere(mask)
        if not len(cells):
            return self.centre[None], spacing
        return origin + spacing * cells, spacing

    def axis(self):
        """Longest direction, from the exact spread of the surface."""
        corners = self.verts[self.tris]
        weight = self.areas / self.area
        mids = corners.mean(axis=1)
        mid = weight @ mids
        rel = corners - mid
        total = rel.sum(axis=1)
        spread = (np.einsum('t,tki,tkj->ij', weight, rel, rel)
                  + np.einsum('t,ti,tj->ij', weight, total, total)) / 12
        return mid, np.linalg.eigh(spread)[1][:, -1]


def _spread(points, start, reach):
    """Shortest distances from one point, hopping no further than reach."""
    dist = np.full(len(points), np.inf)
    dist[start] = 0
    done = np.zeros(len(points), bool)
    for _ in range(len(points)):
        k = int(np.argmin(np.where(done, np.inf, dist)))
        if done[k] or not np.isfinite(dist[k]):
            break
        done[k] = True
        hop = np.linalg.norm(points - points[k], axis=1)
        dist = np.where(hop <= reach, np.minimum(dist, dist[k] + hop), dist)
    return dist


def path_lengths(path):
    return np.concatenate(([0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))))


def along(path, s):
    """Points at distances s along a polyline."""
    t = path_lengths(path)
    return np.stack([np.interp(s, t, path[:, k]) for k in range(3)], axis=-1)


def project(path, point):
    """Distance along the polyline of the spot nearest to a point."""
    t = path_lengths(path)
    a, d = path[:-1], np.diff(path, axis=0)
    u = np.clip(np.einsum('ij,ij->i', point - a, d) / np.maximum((d * d).sum(1), 1e-30), 0, 1)
    gap = np.linalg.norm(a + u[:, None] * d - point, axis=1)
    k = int(np.argmin(gap))
    return float(t[k] + u[k] * (t[k + 1] - t[k]))


def _straight(shape):
    """Centre line of a straight tube, or None when it bends."""
    mid, axis = shape.axis()
    reach = (shape.verts - mid) @ axis
    ends = reach.min(), reach.max()
    rel = shape.points - mid
    t = rel @ axis
    side = rel - t[:, None] * axis
    far = np.linalg.norm(side, axis=1)
    edges = np.linspace(ends[0], ends[1], 11)
    rows = [(t >= lo) & (t <= hi) for lo, hi in zip(edges, edges[1:])]
    rows = [r for r in rows if r.sum() > 20]
    drift = max((np.linalg.norm(side[r].mean(axis=0)) for r in rows), default=0)
    width = np.median([math.sqrt((far[r] ** 2).mean()) for r in rows]) if rows else 0
    # Bends push whole stretches off the axis, or leave most of them thin.
    if drift > 0.3 * far.max() or width < 0.5 * far.max():
        return None
    return np.array([mid + axis * ends[0], mid + axis * ends[1]])


def _bent(shape, dia):
    """Centre line found by walking along the surface from one end."""
    points = shape.points
    reach = max(0.8 * dia, 3 * math.sqrt(shape.area / 900))
    first = _spread(points, 0, reach)
    if np.isfinite(first).mean() < 0.98:
        return None
    first[~np.isfinite(first)] = -1
    dist = _spread(points, int(np.argmax(first)), reach)
    far = float(dist[np.isfinite(dist)].max())
    length = math.sqrt(max(far ** 2 - dia ** 2, 0))
    if length < 3 * dia:
        return None
    lo, hi = 1.2 * dia, length - 0.3 * dia
    edges = np.linspace(lo, hi, int(np.clip((hi - lo) / (0.7 * dia), 2, 48)) + 1)
    rows = [points[(dist >= p) & (dist < q)] for p, q in zip(edges, edges[1:])]
    path = np.array([x.mean(axis=0) for x in rows if len(x) >= 6])
    if len(path) < 2:
        return None
    if len(path) > 4:
        path[1:-1] = (path[:-2] + 2 * path[1:-1] + path[2:]) / 4
    return _to_ends(path, points, dia)


def tube(shape):
    """Centre line and bore diameter of a pipe or cable, bent or straight."""
    path = _straight(shape)
    if path is None:
        # Exact for a capped cylinder, close for other long thin shapes.
        dia = 4 * shape.volume / shape.area
        for _ in range(50):
            rest = shape.area - math.pi * dia ** 2 / 2
            if rest <= 0.3 * shape.area:
                break
            dia = 4 * shape.volume / rest
        path = _bent(shape, dia)
        if path is not None:
            gaps = [min(np.linalg.norm(along(path, project(path, p)) - p), 1e9)
                    for p in shape.points[:200]]
            outer = 2 * float(np.percentile(gaps, 90))
            if outer > 1.4 * dia:       # a hollow pipe: walls are thin, bore is wide
                path = _bent(shape, outer)
        if path is None:
            mid, axis = shape.axis()
            reach = (shape.verts - mid) @ axis
            path = np.array([mid + axis * reach.min(), mid + axis * reach.max()])
    length = float(path_lengths(path)[-1])
    probe = along(path, np.linspace(0.15, 0.85, 9) * length)
    if shape.closed and sum(shape.inside(p) for p in probe) >= 5:
        return path, 2 * math.sqrt(shape.volume / length / math.pi)
    gaps = [shape.tree.find_nearest(p.tolist())[3] for p in probe]
    return path, 2 * float(np.percentile(gaps, 75))


def _to_ends(path, points, dia):
    """Lengthen the centre line to the real ends of the tube."""
    out = [p for p in path]
    for end in (0, 1):
        line = out if end else out[::-1]
        tip, before = line[-1], line[-2]
        way = (tip - before) / max(np.linalg.norm(tip - before), 1e-12)
        near = points[np.linalg.norm(points - tip, axis=1) < 2.6 * dia]
        side = near - tip
        ahead = side @ way
        off = np.linalg.norm(side - ahead[:, None] * way, axis=1)
        ahead = ahead[(off < 0.75 * dia) & (ahead > 0)]
        if len(ahead):
            line.append(tip + way * ahead.max())
        out = line if end else line[::-1]
    return np.array(out)


def contacts(a, b, distance):
    """Centres of the separate places where two shapes touch or overlap."""
    low = np.maximum(a.low, b.low) - distance
    high = np.minimum(a.high, b.high) + distance
    if (low > high).any():
        return []
    found = []
    for one, two in ((a, b), (b, a)):
        pts = one.points
        for p in pts[((pts >= low) & (pts <= high)).all(axis=1)]:
            gap = two.tree.find_nearest(p.tolist(), distance)[0]
            if gap is not None or (two.closed and two.inside(p)):
                found.append(p)
    if not found:
        if a.tree.overlap(b.tree):
            return [nearest_spot(a, b)]
        return []
    found = np.array(found)
    join = max(4 * distance, 0.8 * min(s.volume * 4 / s.area for s in (a, b)))
    label = np.arange(len(found))
    close = np.linalg.norm(found[:, None] - found[None], axis=2) <= join
    while True:
        new = np.where(close, label[None], len(found)).min(axis=1)
        if (new == label).all():
            break
        label = new
    return [found[label == k].mean(axis=0) for k in np.unique(label)]


def nearest_spot(a, b):
    """Midpoint of the closest pair of surface points."""
    best, spot = np.inf, (a.centre + b.centre) / 2
    for one, two in ((a, b), (b, a)):
        for p in one.points:
            loc, _, _, gap = two.tree.find_nearest(p.tolist())
            if gap is not None and gap < best:
                best, spot = gap, (p + np.array(loc)) / 2
    return spot
