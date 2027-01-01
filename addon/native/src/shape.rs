// SPDX-License-Identifier: GPL-3.0-or-later
//! Lines through cables and pipes, and what hangs on them. As geometry.py, anchor.py and look.py do it.

use crate::arena::Arena;
use libm::sqrt;

type V = [f64; 3];

fn at(p: &[f64], k: usize) -> V {
    [p[3 * k], p[3 * k + 1], p[3 * k + 2]]
}

fn put(p: &mut [f64], k: usize, v: V) {
    p[3 * k..3 * k + 3].copy_from_slice(&v);
}

fn add(a: V, b: V, t: f64) -> V {
    [a[0] + b[0] * t, a[1] + b[1] * t, a[2] + b[2] * t]
}

fn sub(a: V, b: V) -> V {
    add(a, b, -1.0)
}

fn dot(a: V, b: V) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

fn cross(a: V, b: V) -> V {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

fn unit(a: V) -> V {
    let size = sqrt(dot(a, a)).max(1e-12);
    [a[0] / size, a[1] / size, a[2] / size]
}

/// The distance along the line of each of its points.
fn lengths(path: &[f64], out: &mut [f64]) {
    out[0] = 0.0;
    for k in 1..out.len() {
        let d = sub(at(path, k), at(path, k - 1));
        out[k] = out[k - 1] + sqrt(dot(d, d));
    }
}

/// Direction at each point, from the points beside it.
fn ways(path: &[f64], out: &mut [f64]) {
    let m = path.len() / 3;
    for k in 0..m {
        let (a, b) = (k.saturating_sub(1), (k + 1).min(m - 1));
        let d = sub(at(path, b), at(path, a));
        let half = if b - a == 2 { 0.5 } else { 1.0 };
        put(out, k, unit([d[0] * half, d[1] * half, d[2] * half]));
    }
}

/// Evenly spaced centres with two steady directions across the path. Returns nothing, as look._frames without the length.
pub fn frames(path: &[f64], centre: &mut [f64], side: &mut [f64], up: &mut [f64], arena: &mut Arena) -> Result<i32, i32> {
    let (m, n) = (path.len() / 3, centre.len() / 3);
    let t = arena.take::<f64>(m)?;
    lengths(path, t);
    let (total, mut k) = (t[m - 1], 0);
    for i in 0..n {
        let s = if i == n - 1 { total } else { total / (n - 1) as f64 * i as f64 };
        while k + 2 < m && t[k + 1] <= s {
            k += 1;
        }
        let long = t[k + 1] - t[k];
        let u = if long > 0.0 { ((s - t[k]) / long).min(1.0) } else { 0.0 };
        put(centre, i, add(at(path, k), sub(at(path, k + 1), at(path, k)), u));
    }
    ways(centre, up);
    let mut x = cross(at(up, 0), [0.31, 0.52, 0.79]);
    for i in 0..n {
        let way = at(up, i);
        x = unit(sub(x, [way[0] * dot(x, way), way[1] * dot(x, way), way[2] * dot(x, way)]));
        put(side, i, x);
        put(up, i, cross(way, x));
    }
    Ok(1)
}

/// For each point the distance along the line of the closest spot on it, and the distance to that spot.
pub fn project(path: &[f64], points: &[f64], spot: &mut [f64], gap: &mut [f64], arena: &mut Arena) -> Result<i32, i32> {
    let m = path.len() / 3;
    let t = arena.take::<f64>(m)?;
    lengths(path, t);
    for i in 0..spot.len() {
        let (p, mut best, mut where_) = (at(points, i), f64::INFINITY, 0.0);
        for k in 0..m - 1 {
            let (a, d) = (at(path, k), sub(at(path, k + 1), at(path, k)));
            let u = (dot(sub(p, a), d) / dot(d, d).max(1e-30)).clamp(0.0, 1.0);
            let off = sub(add(a, d, u), p);
            let far = dot(off, off);
            if far < best {
                (best, where_) = (far, t[k] + u * (t[k + 1] - t[k]));
            }
        }
        (spot[i], gap[i]) = (where_, sqrt(best));
    }
    Ok(1)
}

/// Moves points along with a line, keeping their distance to it, as anchor._carry.
pub fn carry(rest: &[f64], now: &[f64], points: &[f64], out: &mut [f64], arena: &mut Arena) -> Result<i32, i32> {
    let m = rest.len() / 3;
    let (old, new) = (arena.take::<f64>(3 * m)?, arena.take::<f64>(3 * m)?);
    ways(rest, old);
    ways(now, new);
    for i in 0..points.len() / 3 {
        let (p, mut best, mut k, mut u) = (at(points, i), f64::INFINITY, 0, 0.0);
        for j in 0..m - 1 {
            let (a, d) = (at(rest, j), sub(at(rest, j + 1), at(rest, j)));
            // The caps may stick out a little, so only the inner joints of the line stop a point
            let (low, high) = (if j == 0 { -9.0 } else { 0.0 }, if j == m - 2 { 9.0 } else { 1.0 });
            let v = (dot(sub(p, a), d) / dot(d, d).max(1e-30)).max(low).min(high);
            let off = sub(add(a, d, v), p);
            let far = dot(off, off);
            if far < best {
                (best, k, u) = (far, j, v);
            }
        }
        let d = sub(at(rest, k + 1), at(rest, k));
        let (long, v) = (sqrt(dot(d, d).max(1e-30)), u.clamp(0.0, 1.0));
        let between = |rows: &[f64]| {
            let (a, b) = (at(rows, k), at(rows, k + 1));
            [a[0] * (1.0 - v) + b[0] * v, a[1] * (1.0 - v) + b[1] * v, a[2] * (1.0 - v) + b[2] * v]
        };
        let (before, after) = (unit(between(old)), unit(between(new)));
        let off = sub(p, add(at(rest, k), d, u));
        // The smallest turn that takes the old direction to the new one
        let (axis, cos) = (cross(before, after), dot(before, after));
        let turned = add(add([off[0] * cos, off[1] * cos, off[2] * cos], cross(axis, off), 1.0), axis, dot(axis, off) / (1.0 + cos).max(1e-6));
        put(out, i, add(add(between(now), after, (u - v) * long), turned, 1.0));
    }
    Ok(1)
}

/// Where labels may go, the best place first: how far to the side and up from their spot, as SPOTS in tags.py.
const SIDES: [(f64, f64); 7] = [(1.0, 1.0), (-1.0, 1.0), (1.0, -1.0), (-1.0, -1.0), (1.0, 2.2), (-1.0, 2.2), (0.0, 3.2)];

/// Finds places for labels one after the other, so that none covers another, as tags._arranged.
///
/// labels: x, y, side where it was (or -1, or -2 for one that has a fixed place), number of tries. sizes: width, height, number of sides
/// of each try, the largest first. out: try and side that fit (or -1), x and y.
pub fn arrange(labels: &[f64], sizes: &[f64], room: &[f64], gap: f64, out: &mut [f64], arena: &mut Arena) -> Result<i32, i32> {
    let n = labels.len() / 4;
    let taken = arena.take::<f64>(4 * n)?;
    let (mut count, mut first) = (0, 0);
    for i in 0..n {
        let (px, py, last, tries) = (labels[4 * i], labels[4 * i + 1], labels[4 * i + 2], labels[4 * i + 3] as usize);
        let out = &mut out[4 * i..4 * i + 4];
        out[0] = -1.0;
        'label: for t in 0..tries {
            let at = first + t;
            if 3 * at + 3 > sizes.len() {
                return Err(crate::WRONG_INPUT);
            }
            let (w, h, sides) = (sizes[3 * at], sizes[3 * at + 1], (sizes[3 * at + 2] as usize).min(7));
            let before = if last >= 0.0 && (last as usize) < sides { 1 } else { 0 };
            for turn in 0..if last == -2.0 { 1 } else { sides + before } {
                let k = if turn < before { last as usize } else { turn - before };
                let (mut x, mut y) = (px, py);
                if last != -2.0 {
                    let (sx, sy) = SIDES[k];
                    x += if sx > 0.0 { gap * sx } else if sx < 0.0 { -w - gap } else { -w / 2.0 };
                    y += if sy > 0.0 { gap * sy.min(1.0) + (sy - 1.0) * h * 0.6 } else { -h - gap * 2.0 };
                    if room[0] < px && px < room[2] && room[1] < py && py < room[3] {
                        x = x.max(room[0] + 4.0).min((room[2] - w - 4.0).max(room[0] + 4.0));
                        y = y.min(room[3] - h - 4.0).max(room[1] + 4.0);
                    }
                    let free = taken[..4 * count].chunks_exact(4).all(|b| x >= b[0] + b[2] + 3.0 || b[0] >= x + w + 3.0 || y >= b[1] + b[3] + 3.0 || b[1] >= y + h + 3.0);
                    if !free {
                        continue;
                    }
                }
                taken[4 * count..4 * count + 4].copy_from_slice(&[x, y, w, h]);
                count += 1;
                out.copy_from_slice(&[t as f64, k as f64, x, y]);
                break 'label;
            }
        }
        first += tries;
    }
    Ok(1)
}
