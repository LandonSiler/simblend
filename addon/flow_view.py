# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the flow of an endless live run straight into the 3D view.

It shows the same pieces as look.py makes for a result of Calculate, but the graphics card moves them: their shapes are handed over once after
a change, and then only a small table with the numbers of the current frame. So nothing in the scene changes while the simulation runs.
"""
import math

import bpy
import numpy as np
from bpy.app.handlers import persistent

from . import clock, look
from .pace import timed

WIDE = 1024                 # texels in a row of a table
PIECES = {look.MOVER, look.CONTENT, look.BUBBLE, look.PHOTON}       # drawn as single quads that turn to the viewer
SKINS = (look.GROUND, look.SOLID, look.TUBE, look.TANK, look.CHARGE, look.ARC, look.HEAT, look.AURA)      # in this order
CORNERS = np.array(((-1, -1), (1, -1), (1, 1), (-1, 1)), np.float32)
SETTINGS = ('speed', 'amount', 'size', 'length', 'dot_size', 'drift', 'waves', 'bubbles', 'foam', 'pulse', 'pulse_spacing', 'swell', 'tint',
            'opacity', 'gloss', 'glow', 'piece_opacity', 'piece_glow', 'softness', 'reach', 'aura', 'heat', 'photons')

shown = {}                  # {name of a scene: {domain: Layer}}
_gpu = dict(shaders=None, handle=None, fault=None, said=False)


# ---- what is drawn

class Layer:
    """All that is drawn of one network."""

    def __init__(self, domain, routes, first):
        self.domain = domain
        self.pieces, self.skins = [], {}        # rows of numbers until they are on the graphics card
        self.ways = self.cells = self.tones = None
        self.fresh = True                       # whether the shapes have to be handed over
        self.batches, self.textures, self.ubo = [], {}, None
        self.first, self.lengths = first, np.maximum(np.asarray(routes.lengths, float), 1e-9)
        self.beats, self.arcs = np.ones(len(self.lengths)), np.ones(len(self.lengths))       # lengths of a pulse and of a wave along each route
        self.ride = self.moved = np.zeros(len(self.lengths))

    def set(self, rows, colors, moved, settings):
        """Take the numbers of one frame. moved: how far each route moves until the next."""
        n, first, last = rows['a'].size, self.first, self.first + len(self.lengths)
        cells = np.zeros((n, 8), np.float32)
        for k, key in enumerate('abcdefg'):
            cells[:, k] = rows[key].ravel()
        ride, speed = rows['b'].ravel()[first:last].astype(float), settings['speed']
        beat = self.beats * max(settings['pulse_spacing'], 1e-3)
        # Only the part of a turn counts. It is taken here, where numbers are fine enough for a run that goes on for days
        cells[first:last, 0], cells[first:last, 7] = np.mod(ride * speed / self.arcs, 1), moved * speed / self.arcs
        cells[first:last, 1], cells[first:last, 4] = np.mod(ride * speed / self.lengths, 1), moved * speed / self.lengths
        cells[first:last, 5], cells[first:last, 6] = np.mod(ride * speed / beat, 1), moved * speed / beat
        self.cells, self.tones = cells.reshape(-1, 4), np.column_stack((colors, np.ones(len(colors)))).astype(np.float32)
        self.textures.pop('cells', None)
        self.textures.pop('tones', None)


def _triangles(corners, sizes):
    """Three corners for each triangle of faces with any number of corners."""
    if not len(sizes):
        return np.zeros((0, 3), np.int32)
    out, starts = [], np.cumsum(sizes) - sizes
    for size in np.unique(sizes):
        at = starts[sizes == size]
        for k in range(1, size - 1):
            out.append(np.stack((corners[at], corners[at + k], corners[at + k + 1]), -1))
    return np.concatenate(out).astype(np.int32)


def _nearest(points, picks, first):
    """For every point the closest of a few others."""
    if len(picks) == 1:
        return np.full(len(points), first, np.float32)
    out = np.empty(len(points), np.float32)
    square = (picks ** 2).sum(1)
    for a in range(0, len(points), 4000):
        some = points[a:a + 4000]
        out[a:a + 4000] = first + np.argmin(square - 2 * some @ picks.T, axis=1)
    return out


def making(sim, domain, points, tints, routes):
    """Make the Layer of a network, with a pause after each piece. It comes last."""
    first, store = len(points.parts), look.gather(sim, domain, points, routes)
    yield
    layer = Layer(domain, routes, first)
    starts = np.searchsorted(tints.owner, np.arange(first + 1))
    place = tints.place.astype(np.float32)
    owners = [*range(first), *routes.owners]
    ways = np.zeros((max(len(routes.paths), 1) * look.STEPS, 3, 4), np.float32)
    base, at = None, 0
    for spots, corners, sizes, data in store.chunks:
        kind, n = data['kind'], len(spots)
        if kind == look.CUTTER or not n:
            continue
        row = data.get('row', 0)
        k = owners[int(row if np.ndim(row) == 0 else row[0])]
        a, b = starts[k], starts[k + 1]
        tone = _nearest(spots, place[a:b], a) if b > a else np.zeros(n, np.float32)
        if kind == look.ROUTE:
            r = int(row) - first
            part = ways[r * look.STEPS:(r + 1) * look.STEPS]
            part[:, 0, :3], part[:, 0, 3], part[:, 1, :3], part[:, 2, :3] = spots, tone, data['side'], data['up']
            continue
        out = np.zeros((n, 20), np.float32)
        out[:, :3], out[:, 3], out[:, 15] = spots, kind, tone
        out[:, 6], out[:, 7] = row, (int(row) - first) * look.STEPS if kind == look.MOVER else data.get('base', 0)
        for j, key in enumerate('abcdefg'):
            if key in data:
                out[:, 8 + j] = data[key]
        if 'side' in data:
            out[:, 16:19] = data['side']
        if kind in PIECES:
            layer.pieces.append(out)
        else:
            if 'up' in data:        # arcs need both directions, and no color of their own place
                out[:, 4:6], out[:, 19] = data['up'][:, :2], data['up'][:, 2]
            if kind == look.ARC:
                layer.arcs[int(row) - first] = data['g']
            elif kind == look.TUBE and int(row) >= first:
                layer.beats[int(row) - first] = data['d']
            rows, tris, count = layer.skins.setdefault(kind, ([], [], [0]))
            rows.append(out)
            tris.append(_triangles(corners, sizes) + count[0])
            count[0] += n
        at += n
        if at > 6000:
            at = 0
            yield
    layer.ways = ways.reshape(-1, 4)
    if layer.pieces:
        layer.pieces = np.concatenate(layer.pieces)
        order = np.random.default_rng(0).permutation(len(layer.pieces))      # so that none of them always covers the others
        layer.pieces = layer.pieces[order]
    yield
    layer.skins = {kind: (np.concatenate(rows), np.concatenate(tris)) for kind, (rows, tris, _n) in layer.skins.items()}
    yield layer


def settings(net, domain):
    """The numbers of the look that is picked, as the nodes of a calculated one get them."""
    own = net.look if domain == 'FLUID' else net.power_look
    out = {key: getattr(own, key) for key in SETTINGS}
    out.update(contents=look.CONTENTS.index(own.contents) if net.show_field else 0, movers=look.MOVERS.index(own.movers) if net.show_particles else 0,
               charge=int(net.charge_model), pale=0.3, tint_color=tuple(own.tint_color))
    if domain == 'ELECTRIC' and net.electric_color == 'SIGNAL':     # signals are told apart by their color, so nothing may tint or bleach it
        out.update(pale=0.04, tint=0.0, piece_glow=min(own.piece_glow, 0.6), glow=min(own.glow, 0.4))
    return out


# ---- the graphics card

COMMON = """
#define cell(t, i) texelFetch(t, ivec2((i) % WIDE, (i) / WIDE), 0)
#define TAU 6.2831853
float chance(float n) { return fract(sin(mod(n, 6151.0) * 12.9898) * 43758.5453); }
vec3 chance3(float n) { return vec3(chance(n), chance(n + 71.3), chance(n + 173.9)); }
vec3 toward(vec3 p) { return look.eye.w > 0.5 ? normalize(look.eye.xyz - p) : look.eye.xyz; }
"""
PIECE_VERTEX = COMMON + """
void main()
{
  int kind = int(P.w + 0.5), row = int(K.z + 0.5), base = int(K.w + 0.5);
  vec4 one = cell(cells, row * 2), two = cell(cells, row * 2 + 1);
  vec3 at = P.xyz, way = vec3(0.0, 0.0, 1.0), box = vec3(0.0);
  float r = 0.0, far = 1.0, form = 0.0, whiter = 0.0, glow = look.piece_glow, fade = look.piece_opacity;
  int tone = int(B.w + 0.5);
  bool on = false;
  if (kind == MOVER) {
    float s = fract(A.x + one.y + look.part * two.x) * (STEPS - 1.001);
    int i = base + int(s);
    float f = fract(s);
    vec4 here = cell(ways, i * 3), there = cell(ways, i * 3 + 3);
    at = mix(here.xyz, there.xyz, f) + mix(cell(ways, i * 3 + 1).xyz, cell(ways, i * 3 + 4).xyz, f) * A.y
         + mix(cell(ways, i * 3 + 2).xyz, cell(ways, i * 3 + 5).xyz, f) * A.z;
    way = (there.xyz - here.xyz) * one.w;
    tone = int(here.w + 0.5);
    r = B.x * look.size;
    on = one.z > 0.002 && A.w < look.amount && look.movers > 0.5 && look.movers < 4.5;
    form = look.movers;
    far = look.movers < 1.5 ? 1.0 + one.z * look.length : 1.0;
    box = vec3(0.85 * r);
    whiter = look.pale;
  }
  else if (kind == CONTENT) {
    float full = clamp((one.x - at.z) / A.z + 0.5, 0.0, 1.0);
    if (look.contents < 1.5) {
      vec3 q = at * 2.5 / A.z;
      float t = look.seconds * 1.3;
      vec3 swirl = vec3(sin(q.y * 0.71 + t) + sin(q.z * 0.93 - t * 0.7), sin(q.z * 0.67 + t * 1.1) + sin(q.x * 0.89 - t * 0.6), sin(q.x * 0.73 + t * 0.9) + sin(q.y * 0.97 - t * 0.8));
      at += S.xyz + swirl * 0.3 * A.z * look.drift * A.y;
      r = B.x * full * look.dot_size;
      on = look.contents > 0.5 && r > 1e-6;
    }
    else {
      at.z += A.z * (full - 1.0) * 0.5;
      box = 0.43 * A.z * vec3(1.0, 1.0, full);
      form = 3.0;
      r = A.z;
      on = look.contents > 2.5 && full > 0.02 && A.y > 0.5;
      whiter = S.w * look.pale * 0.8;
    }
  }
  else if (kind == BUBBLE) {
    float tall = min(one.x, A.x) - at.z;
    float rise = fract(A.y + look.seconds * (0.5 + A.y) * 0.22);
    at += vec3(sin(look.seconds * 3.0 + A.y * 40.0) * A.z * 0.006, 0.0, rise * tall);
    r = B.x * (0.6 + 0.6 * rise);
    on = tall / A.z > 0.03 && A.w < max(look.bubbles * (abs(look.contents - 2.0) < 0.5 ? 1.0 : 0.0), two.x);
    whiter = 0.55;
  }
  else {
    vec4 shift = cell(cells, base * 2), more = cell(cells, base * 2 + 1);
    vec4 turn = vec4(more.xyz, shift.w);      // x y z and w of a quaternion
    way = vec3(cos(one.w) * cos(one.y), cos(one.w) * sin(one.y), sin(one.w));
    vec3 face = S.xyz + 2.0 * cross(turn.xyz, cross(turn.xyz, S.xyz) + turn.w * S.xyz);
    at = at + 2.0 * cross(turn.xyz, cross(turn.xyz, at) + turn.w * at) + shift.xyz;
    float time = fract(A.x + look.seconds * 0.8);
    at += way * (1.0 - time) * A.z * 0.8;
    r = B.x * min(time * 5.0, 1.0);
    far = 5.0;
    on = dot(face, way) > 0.03 && A.w < min(two.z, 1.0) * look.photons;
    fade = 0.35 + time * 0.65;
    glow = -1.0;
    form = 1.0;
  }
  vec3 v = toward(at), along = way - v * dot(way, v);
  float side = length(along), full_ = max(length(way), 1e-9);
  along = side > 1e-4 * full_ ? along / side : look.up.xyz;
  side /= full_;
  float reach = sqrt(far * far * side * side + 1.0 - side * side);
  if (form > 1.5 && form < 2.5) reach = max(1.3 * side, 1.0);
  if (form < 0.5 || form > 3.5) { along = look.up.xyz; reach = 1.0; }
  vec3 across = cross(along, v);
  bool cube = form > 2.5 && form < 3.5;
  float w = cube ? length(box) * 1.05 : r;
  vec3 spot = at + across * K.x * w + along * K.y * w * (cube ? 1.0 : reach);
  vec3 color = mix(cell(tones, tone).rgb, look.tint_color.rgb, look.tint);
  shade = vec4(mix(color, vec3(1.0), whiter), fade);
  if (glow < 0.0) { shade.rgb = vec3(1.0, 0.5, 0.04); }
  uv = vec4(K.xy, form, glow);
  middle = vec4(at, 1.0);
  size_ = vec4(box, 0.0);
  from = vec4(spot, 1.0);
  gl_Position = on ? look.view * vec4(spot, 1.0) : vec4(0.0, 0.0, -2.0, 1.0);
}
"""
SCREEN = """
// Strong light gets paler, as in the pictures of Blender. Its 3D view turns what comes out into what a screen needs
vec3 onto_screen(vec3 c)
{
  float most = max(c.r, max(c.g, c.b));
  c = mix(c, vec3(most), 0.12 + 0.18 * clamp(most - 0.5, 0.0, 1.0));
  return vec3(1.0) - exp(-c * 1.1);
}
"""
PIECE_FRAGMENT = COMMON + SCREEN + """
void main()
{
  vec3 v = toward(from.xyz), n = v;
  float form = uv.z, r2 = dot(uv.xy, uv.xy), rim = 0.0;
  if (form > 2.5 && form < 3.5) {
    vec3 o = from.xyz - middle.xyz, d = -v;
    o -= d * 4.0 * length(size_.xyz);
    vec3 low = (-size_.xyz - o) / d, high = (size_.xyz - o) / d, near = min(low, high), end = max(low, high);
    float t = max(near.x, max(near.y, near.z));
    if (t > min(end.x, min(end.y, end.z))) discard;
    n = -sign(d) * step(vec3(t), near);
  }
  else if (form > 1.5 && form < 2.5) {
    float wide = (1.0 - uv.y) * 0.5;
    if (abs(uv.x) > wide) discard;
    n = normalize(look.right.xyz * uv.x / max(wide, 1e-3) * 0.8 + v);
  }
  else {
    if (r2 > 1.0) discard;
    n = normalize(look.right.xyz * uv.x + look.up.xyz * uv.y + v * sqrt(1.0 - r2));
    rim = 1.0 - sqrt(1.0 - r2);
  }
  float light = 0.35 + 0.65 * max(dot(n, normalize(look.right.xyz * 0.4 + look.up.xyz * 0.7 + v * 0.6)), 0.0);
  vec3 color = uv.w < 0.0 ? shade.rgb * 1.5 : shade.rgb * (light + uv.w * 0.85);
  float soft = mix(1.0, (1.0 - rim) * (1.0 - rim), look.softness);
  color_ = vec4(onto_screen(color), shade.a * soft);
}
"""
SKIN_VERTEX = COMMON + """
void main()
{
  int kind = int(P.w + 0.5), row = int(K.z + 0.5);
  vec4 one = cell(cells, row * 2), two = cell(cells, row * 2 + 1);
  vec3 at = P.xyz, n = vec3(0.0), color = mix(cell(tones, int(B.w + 0.5)).rgb, look.tint_color.rgb, look.tint);
  vec4 say = vec4(0.0);         // phase, mask, and two more that depend on the kind
  bool on = true;
  if (kind == TUBE) {
    float phase = A.x / (A.w * look.pulse_spacing) - two.y - look.part * two.z;
    float beat = pow(0.5 + 0.5 * cos(phase * TAU), 4.0), going = one.z > 0.002 ? A.z : 0.0;
    at += S.xyz * beat * going * look.swell;
    n = normalize(S.xyz);
    say = vec4(phase, going, 0.0, 0.0);
    on = abs(look.contents - 2.0) < 0.5;
  }
  else if (kind == SOLID) on = abs(look.contents - 2.0) < 0.5;
  else if (kind == TANK) {
    float share = clamp((one.x - A.y) / (A.z * 0.1), 0.0, 1.0);
    say = vec4(min(one.x, A.w + A.z), look.waves * 0.11 * A.z * share * (0.35 + 0.65 * one.z), 6.0 / A.z, one.x > A.y + 0.001 * A.z ? 1.0 : 0.0);
    on = abs(look.contents - 2.0) < 0.5 && say.w > 0.5;
  }
  else if (kind == GROUND) color = vec3(0.9, 0.5, 0.06);
  else if (kind == AURA) {
    say.y = one.z * (0.85 + 0.15 * sin(look.seconds * 5.0)) * look.aura;
    on = say.y > 0.001;
  }
  else if (kind == HEAT) {
    float warm = one.w * look.heat, outer = A.y > 0.5 ? 1.0 : 0.0;
    float gone = fract(look.seconds * 0.55 + A.y / 3.0) * outer;
    at += S.xyz * A.z * (0.02 + gone * (0.25 + warm * 0.35)) + vec3(0.0, 0.0, A.z * gone * gone * 0.5);
    say = vec4(warm, pow(1.0 - gone, 1.5) * min(warm, 1.0), outer, 0.0);
    on = warm > 0.04;
  }
  else if (kind == CHARGE) {
    float full = two.x, top = A.y + A.z * full;
    color = mix(vec3(0.9, 0.02, 0.01), vec3(1.0, 0.55, 0.02), min(full * 2.0, 1.0));
    color = mix(color, vec3(0.03, 0.85, 0.12), clamp(full * 2.0 - 1.0, 0.0, 1.0));
    say = vec4((min(at.z, top) - A.y) / A.z * 3.0 - look.seconds * sign(two.y), abs(two.y), 0.0, 0.0);
    at += S.xyz;
    at.z = min(at.z, top);
    on = full > 0.002 && look.charge > 0.5;
  }
  else {
    vec3 up = vec3(K.xy, S.w), bend;
    float strand = float(row) * 3.0 + A.y, flash = floor(look.seconds * 12.0), ring = K.w / JAG;
    bool waves = look.movers > 5.5;
    if (waves) bend = vec3(sin((A.x / B.z - one.x - look.part * two.w + A.y / 3.0) * TAU), 0.0, 0.0);
    else {
      float seed = mod(flash, 509.0) * 7.0 + strand * 131.0;
      bend = mix(chance3(floor(ring) * 3.7 + seed), chance3((floor(ring) + 1.0) * 3.7 + seed), fract(ring)) * 2.0 - 1.0;
    }
    float calm = min(B.y * (1.0 - B.y) * 14.0, 1.0), thick = B.x * 0.09 * look.size;
    bend *= B.x * look.reach * calm;
    at += S.xyz * (bend.x + A.z * thick) + up * (bend.y + A.w * thick);
    bool lit = waves || chance(strand * 17.0 + mod(flash, 509.0)) < 0.35 + one.z * 0.6;
    on = lit && one.z > 0.002 && A.y < look.amount && look.movers > 4.5;
    color = mix(color, vec3(1.0), look.pale * 1.5);
  }
  shade = vec4(color, float(kind));
  more = say;
  face = vec4(n, 0.0);
  from = vec4(at, 1.0);
  gl_Position = on ? look.view * vec4(at, 1.0) : vec4(0.0, 0.0, -2.0, 1.0);
}
"""
SKIN_FRAGMENT = COMMON + SCREEN + """
void main()
{
  int kind = int(shade.w + 0.5);
  vec3 p = from.xyz, v = toward(p), n = cross(dFdx(p), dFdy(p)), color = shade.rgb;
  n = length(n) > 0.0 ? normalize(n) : v;
  if (dot(n, v) < 0.0) n = -n;
  if (kind == TUBE) {
    n = normalize(face.xyz);
    if (dot(n, v) < -0.05) discard;
  }
  float alpha = 1.0, glow = 0.3;
  if (kind == TANK) {
    vec2 q = p.xy * more.z;
    float t = look.seconds;
    float top = more.x + more.y * (sin(q.x + t * 1.9) * 0.4 + sin(q.y * 1.3 - t * 1.5) * 0.35 + sin((q.x + q.y) * 0.8 + t * 1.1) * 0.25);
    if (p.z > top) discard;
    if (!gl_FrontFacing) {
      bool above = look.eye.w > 0.5 ? look.eye.z > more.x : v.z > 0.0;
      if (!above) discard;
      // The surface lies between the viewer and this far wall
      p += v * (more.x - p.z) / max(v.z, 1e-3);
      q = p.xy * more.z;
      n = normalize(vec3(-more.y * more.z * (cos(q.x + t * 1.9) * 0.4 + cos((q.x + q.y) * 0.8 + t * 1.1) * 0.2),
                         -more.y * more.z * (cos(q.y * 1.3 - t * 1.5) * 0.45 + cos((q.x + q.y) * 0.8 + t * 1.1) * 0.2), 1.0));
      color = mix(color, vec3(1.0), look.foam * 0.6);
    }
  }
  float facing = 1.0 - abs(dot(n, v));
  float light = 0.35 + 0.65 * max(dot(n, normalize(look.right.xyz * 0.4 + look.up.xyz * 0.7 + v * 0.6)), 0.0);
  if (kind == TUBE || kind == SOLID || kind == TANK) {
    float beat = pow(0.5 + 0.5 * cos(more.x * TAU), 4.0) * more.y * look.pulse;
    if (kind != TUBE) beat = 0.0;
    color = mix(color, vec3(1.0), min(beat * 0.5, 1.0));
    alpha = min(look.opacity + facing * 0.25 + beat * 0.6, 1.0);
    glow = look.glow + beat * 2.5;
    float shine = pow(max(dot(n, normalize(look.right.xyz * 0.3 + look.up.xyz * 0.8 + v)), 0.0), 40.0) * look.gloss;
    color = color * (light + glow) + vec3(shine * 0.35);
    if (kind == SOLID && !gl_FrontFacing) discard;
  }
  else if (kind == ARC) { alpha = look.piece_opacity; color *= light + look.piece_glow; }
  else if (kind == GROUND) color *= light + 0.35;
  else if (kind == AURA) {
    if (!gl_FrontFacing) discard;
    alpha = min((pow(facing, 3.0) + 0.02) * more.y, 0.5);
    color *= 1.0 + more.y * 2.0;
  }
  else if (kind == HEAT) {
    float warm = more.x;
    color = mix(vec3(0.55, 0.012, 0.0), vec3(1.0, 0.16, 0.01), min(warm * 1.4, 1.0));
    color = mix(color, vec3(1.0, 0.62, 0.25), clamp(warm * 1.6 - 0.9, 0.0, 1.0));
    alpha = min(more.y * mix(0.85, (facing * facing + 0.1) * 0.6, more.z), 1.0);
    color *= 0.8 + warm * 3.5;
  }
  else {
    if (!gl_FrontFacing) discard;
    float beat = pow(0.5 + 0.5 * cos(more.x * TAU), 3.0) * more.y;
    color = mix(color, vec3(1.0), beat * 0.25) * (0.9 + beat * 0.6);
    alpha = min(0.5 + beat * 0.5, 1.0);
  }
  color_ = vec4(onto_screen(color), alpha);
}
"""
FIELDS = [('mat4', 'view'), ('vec4', 'eye'), ('vec4', 'right'), ('vec4', 'up'), ('vec4', 'tint_color'),
          *(('float', key) for key in (*SETTINGS, 'contents', 'movers', 'charge', 'pale', 'seconds', 'part'))]


def _shader(name, vertex, fragment, between):
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    info.typedef_source("struct FlowLook {\n" + "\n".join(f"  {kind} {key};" for kind, key in FIELDS) + "\n" +
                        "".join(f"  float spare{k};\n" for k in range(-sum(kind == 'float' for kind, _ in FIELDS) % 4)) + "};\n")
    info.uniform_buf(0, "FlowLook", "look")
    for k, key in enumerate(('cells', 'ways', 'tones')):
        info.sampler(k, 'FLOAT_2D', key)
    for k, key in enumerate('PKABS'):
        info.vertex_in(k, 'VEC4', key)
    out = gpu.types.GPUStageInterfaceInfo(f"simblend_{name}")
    for key in between:
        out.smooth('VEC4', key)
    info.vertex_out(out)
    info.fragment_out(0, 'VEC4', "color_")
    info.define("WIDE", str(WIDE))
    info.define("STEPS", f"{look.STEPS}.0")
    info.define("JAG", f"{look.JAG}.0")
    for key in ('MOVER', 'CONTENT', 'BUBBLE', 'TANK', 'SOLID', 'TUBE', 'ARC', 'AURA', 'HEAT', 'GROUND', 'CHARGE'):
        info.define(key, str(getattr(look, key)))
    info.vertex_source(vertex)
    info.fragment_source(fragment)
    return gpu.shader.create_from_info(info)


def _texture(rows):
    import gpu
    high = max((len(rows) + WIDE - 1) // WIDE, 1)
    full = np.zeros((high * WIDE, 4), np.float32)
    full[:len(rows)] = rows
    return gpu.types.GPUTexture((WIDE, high), format='RGBA32F', data=gpu.types.Buffer('FLOAT', full.size, full.ravel()))


def _batch(rows, tris):
    import gpu
    kind = gpu.types.GPUVertFormat()
    for key in 'PKABS':
        kind.attr_add(id=key, comp_type='F32', len=4, fetch_mode='FLOAT')
    buf = gpu.types.GPUVertBuf(kind, len(rows))
    for k, key in enumerate('PKABS'):
        buf.attr_fill(key, np.ascontiguousarray(rows[:, 4 * k:4 * k + 4]))
    return gpu.types.GPUBatch(type='TRIS', buf=buf, elem=gpu.types.GPUIndexBuf(type='TRIS', seq=tris))


def _hand_over(layer):
    """Put the shapes on the graphics card."""
    layer.fresh, layer.batches = False, []
    if len(layer.pieces):
        n = len(layer.pieces)
        rows = layer.pieces.repeat(4, 0)
        rows[:, 4:6] = np.tile(CORNERS, (n, 1))
        content = rows[:, 3] == look.CONTENT
        rows[content, 19] = np.random.default_rng(1).random(n).astype(np.float32).repeat(4)[content]
        at = np.arange(n, dtype=np.int32)[:, None, None] * 4
        tris = (at + np.array(((0, 1, 2), (0, 2, 3)), np.int32)).reshape(-1, 3)
        layer.batches.append((None, _batch(rows, tris)))
    for kind in SKINS:
        if kind in layer.skins:
            layer.batches.append((kind, _batch(*layer.skins[kind])))
    layer.textures['ways'] = _texture(layer.ways)
    layer.pieces, layer.skins = (), {}


def paint(layers, net, view, eye, right, up, seconds, part):
    """Draw layers into what is bound now. view: the matrix from the world to the picture. eye: the viewer and 1, or the way to them and 0."""
    import gpu
    if _gpu['shaders'] is None:
        _gpu['shaders'] = (_shader("piece", PIECE_VERTEX, PIECE_FRAGMENT, ("shade", "uv", "middle", "size_", "from")),
                           _shader("skin", SKIN_VERTEX, SKIN_FRAGMENT, ("shade", "more", "face", "from")))
    pieces, skins = _gpu['shaders']
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.blend_set('ALPHA')
    try:
        for layer in layers:
            if layer.cells is None:
                continue
            if layer.fresh:
                _hand_over(layer)
            for key in ('cells', 'tones'):
                if key not in layer.textures:
                    layer.textures[key] = _texture(getattr(layer, key))
            now = {**settings(net, layer.domain), 'part': part}
            now['seconds'] = seconds * now['speed'] % 3600.0
            data = np.concatenate([np.asarray(view, np.float32).T.ravel(), *(np.asarray(x, np.float32) for x in (eye, (*right, 0), (*up, 0), (*now['tint_color'], 1))),
                                   np.array([now[key] for kind, key in FIELDS if kind == 'float'], np.float32)])
            data = np.append(data, np.zeros(-len(data) % 4, np.float32)).astype(np.float32)
            if layer.ubo is None:
                layer.ubo = gpu.types.GPUUniformBuf(gpu.types.Buffer('FLOAT', len(data), data))
            else:
                layer.ubo.update(gpu.types.Buffer('FLOAT', len(data), data))
            for kind, batch in layer.batches:
                shader = pieces if kind is None else skins
                shader.bind()
                shader.uniform_block("look", layer.ubo)
                for key, texture in layer.textures.items():
                    shader.uniform_sampler(key, texture)
                gpu.state.depth_mask_set(kind in {None, look.GROUND} and (kind is not None or now['piece_opacity'] > 0.99))
                batch.draw(shader)
    finally:
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE')
        gpu.state.blend_set('NONE')


@timed("Flow in the 3D view")
def draw():
    import gpu
    context = bpy.context
    scene, region = context.scene, context.region_data
    layers = shown.get(scene.name)
    if not layers or not clock.own(scene) or region is None or _gpu['fault']:
        return
    net, back = scene.flow_net, region.view_matrix.inverted()
    right, up, out = (back.col[k].to_3d().normalized() for k in range(3))
    eye = (*back.translation, 1.0) if region.is_perspective else (*out, 0.0)
    at = clock.exact(scene)
    try:
        paint(layers.values(), net, gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix(), eye, right, up,
              at * scene.render.fps_base / scene.render.fps, 0.0 if net.slow else at - math.floor(at))
    except Exception as err:        # an old graphics driver. The way with nodes still works
        _gpu['fault'] = str(err) or type(err).__name__
        print("SimBlend can't draw the flow by itself here:", _gpu['fault'])


def works():
    return not _gpu['fault']


def forget(scene_name=None):
    """Nothing runs any more."""
    if scene_name is None:
        shown.clear()
    else:
        shown.pop(scene_name, None)


def _without(menu, _context):
    col = menu.layout.column()
    col.label(text="Live draws the flow only in the 3D view, so this render doesn't show it.")
    col.label(text="Calculate saves it in the scene. Then render again.")
    col.operator("flow_sim.run", icon='FILE_TICK')


@persistent
def _on_render(scene, *_):
    if shown.get(scene.name) and clock.own(scene) and not _gpu['said']:
        _gpu['said'] = True         # once is enough
        bpy.app.timers.register(lambda: bpy.context.window_manager.popup_menu(_without, title="The Flow Is Missing", icon='INFO'), first_interval=0.3)


def start():
    if not bpy.app.background:
        _gpu['handle'] = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_VIEW')
        bpy.app.handlers.render_complete.append(_on_render)


def stop():
    if _gpu['handle']:
        bpy.types.SpaceView3D.draw_handler_remove(_gpu['handle'], 'WINDOW')
        _gpu['handle'] = None
        bpy.app.handlers.render_complete.remove(_on_render)
    shown.clear()
