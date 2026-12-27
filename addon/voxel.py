# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn meshes into grids of interior cells."""
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def tree_from_object(obj, depsgraph, matrix):
    """BVH of the evaluated mesh, with vertices transformed by matrix."""
    ev = obj.evaluated_get(depsgraph)
    mesh = ev.to_mesh()
    try:
        if mesh is None or not mesh.polygons:
            return None, None
        verts = [matrix @ v.co for v in mesh.vertices]
        polys = [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys), np.array(verts)


def fill(tree, origin, spacing, dims, bounds):
    """Interior cells, by majority vote of ray parity along the three axes.

    Returns the mask and the share of candidate cells where the axes disagree,
    which is high for meshes with holes.
    """
    votes = np.zeros(dims, np.int8)
    low, high = bounds
    eps = spacing * 1e-4
    for ax in range(3):
        u, v = [a for a in range(3) if a != ax]
        direction = Vector((0, 0, 0))
        direction[ax] = 1
        centres = origin[ax] + spacing * np.arange(dims[ax])
        for a in range(dims[u]):
            # The tiny offset keeps rays off edges shared by two faces.
            cu = origin[u] + spacing * (a + 0.00137)
            if cu < low[u] or cu > high[u]:
                continue
            for b in range(dims[v]):
                cv = origin[v] + spacing * (b + 0.00271)
                if cv < low[v] or cv > high[v]:
                    continue
                start = Vector((0, 0, 0))
                start[u], start[v] = cu, cv
                start[ax] = low[ax] - spacing
                hits = []
                while len(hits) < 256:
                    loc = tree.ray_cast(start, direction)[0]
                    if loc is None:
                        break
                    hits.append(loc[ax])
                    start[ax] = loc[ax] + eps
                if len(hits) < 2:
                    continue
                inside = np.searchsorted(hits, centres) % 2 == 1
                if len(hits) % 2:
                    inside &= centres < hits[-1]
                sel = [0, 0, 0]
                sel[ax], sel[u], sel[v] = slice(None), a, b
                votes[tuple(sel)] += inside
    mask = votes >= 2
    unsure = ((votes == 1) | (votes == 2)).sum() / max((votes > 0).sum(), 1)
    return mask, float(unsure)
