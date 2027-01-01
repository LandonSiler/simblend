// SPDX-License-Identifier: GPL-3.0-or-later
//! What dissolved acids, bases and salts do in water, as reactor.Water: the pH at which the charges cancel out, and how
//! much of each family is in which of its members.

use crate::arena::Arena;
use crate::{dense, NO_ANSWER};
use core::f64::consts::LN_10;
use libm::{exp, log, log1p, sqrt};

/// What is the same in all cells.
pub struct Set<'a> {
    ns: usize,
    nf: usize,
    np: usize,
    /// the family of each member, and the first member of each family
    of: &'a [i32],
    first: &'a [i32],
    /// the two ions of each pair
    plus: &'a [i32],
    minus: &'a [i32],
    z: &'a [f64],
    gave: &'a [f64],
}

impl<'a> Set<'a> {
    pub fn new(ns: usize, nf: usize, np: usize, which: &'a [i32], own: &'a [f64]) -> Option<Self> {
        let (of, rest) = which.split_at(ns);
        let (first, rest) = rest.split_at(nf);
        let (plus, minus) = rest.split_at(np);
        let (z, gave) = own.split_at(ns);
        let fits = of.iter().all(|&k| k >= 0 && (k as usize) < nf) && first.iter().chain(plus).chain(minus).all(|&k| k >= 0 && (k as usize) < ns);
        fits.then_some(Set { ns, nf, np, of, first, plus, minus, z, gave })
    }

    fn ions(&self) -> impl Iterator<Item = (usize, usize)> + '_ {
        self.plus.iter().zip(self.minus).map(|(&a, &b)| (a as usize, b as usize))
    }
}

/// One cell. The caller keeps all of it, in this order.
struct Cell<'b> {
    lnk: &'b [f64],
    lnp: &'b [f64],
    lnw: f64,
    tied: &'b mut [f64],
    base: &'b mut [f64],
    grip: &'b mut [f64],
    lng: &'b mut f64,
    ionic: &'b mut f64,
}

impl<'b> Cell<'b> {
    fn new(set: &Set, each: &'b mut [f64]) -> Self {
        let (lnk, rest) = each.split_at_mut(set.ns);
        let (lnp, rest) = rest.split_at_mut(set.np);
        let (tied, rest) = rest.split_at_mut(set.ns);
        let (base, rest) = rest.split_at_mut(set.ns);
        let (grip, rest) = rest.split_at_mut(set.np);
        let [lnw, lng, ionic] = rest else { unreachable!() };
        Cell { lnk, lnp, lnw: *lnw, tied, base, grip, lng, ionic }
    }

    /// Ions hold on to each other more, the more of them there are (Davies).
    fn strength(&mut self, set: &Set, ionic: f64) {
        let some = ionic.max(0.0).min(0.7);
        let root = sqrt(some);
        *self.ionic = ionic;
        *self.lng = -0.509 * LN_10 * (root / (1.0 + root) - 0.3 * some);
        for s in 0..set.ns {
            let z0 = set.z[set.first[set.of[s] as usize] as usize];
            self.base[s] = self.lnk[s] + *self.lng * (z0 * z0 - set.z[s] * set.z[s]);
        }
        for (p, (a, b)) in set.ions().enumerate() {
            let (a, b) = (set.z[a], set.z[b]);
            self.grip[p] = self.lnp[p] + *self.lng * (a * a + b * b - (a + b) * (a + b));
        }
    }

    fn plain(&self, ph: f64) -> (f64, f64) {
        (exp(-LN_10 * ph - *self.lng), exp(self.lnw + LN_10 * ph - *self.lng))
    }

    /// How a family divides at this pH. Returns the logs of the largest member and of the sum over it, for each family.
    fn share(&self, set: &Set, total: &[f64], ph: f64, w: &mut [f64], top: &mut [f64], sum: &mut [f64], out: &mut [f64]) {
        top.fill(f64::NEG_INFINITY);
        sum.fill(0.0);
        for s in 0..set.ns {
            w[s] = self.base[s] + LN_10 * ph * set.gave[s] + self.tied[s];
            let f = set.of[s] as usize;
            top[f] = top[f].max(w[s]);
        }
        for s in 0..set.ns {
            let f = set.of[s] as usize;
            w[s] = exp(w[s] - top[f]);
            sum[f] += w[s];
        }
        for s in 0..set.ns {
            let f = set.of[s] as usize;
            out[s] = total[f] * w[s] / sum[f];
        }
    }

    fn ionic(&self, set: &Set, c: &[f64], ph: f64) -> f64 {
        let (h, oh) = self.plain(ph);
        let mut out = h + oh;
        for s in 0..set.ns {
            out += c[s] * set.z[s] * set.z[s];
        }
        for (p, (a, b)) in set.ions().enumerate() {
            let (za, zb) = (set.z[a], set.z[b]);
            let held = exp(self.grip[p] - self.tied[a] - self.tied[b]) * c[a] * c[b];
            out += held * ((za + zb) * (za + zb) - za * za - zb * zb);
        }
        0.5 * out
    }
}

struct Room<'a> {
    w: &'a mut [f64],
    top: &'a mut [f64],
    sum: &'a mut [f64],
    mean: &'a mut [f64],
    spread: &'a mut [f64],
    logs: &'a mut [f64],
    right: &'a mut [f64],
    mat: &'a mut [f64],
    size: &'a mut [f64],
}

/// The pH and the members without pairs of ions.
fn charges(set: &Set, cell: &Cell, total: &[f64], ph: &mut f64, out: &mut [f64], r: &mut Room) {
    let (mut low, mut high) = (-1.5, 15.5);
    let mut at = ph.max(-1.4).min(15.4);
    for _ in 0..60 {
        cell.share(set, total, at, r.w, r.top, r.sum, out);
        let (h, oh) = cell.plain(at);
        let mut off = h - oh;
        r.mean.fill(0.0);
        r.spread.fill(0.0);
        for s in 0..set.ns {
            let f = set.of[s] as usize;
            off += out[s] * set.z[s];
            r.mean[f] += out[s] * set.gave[s];
            r.spread[f] += out[s] * set.gave[s] * set.gave[s];
        }
        if off > 0.0 { low = at } else { high = at }
        let wide: f64 = (0..set.nf).map(|f| r.spread[f] - r.mean[f] * r.mean[f] / total[f].max(1e-300)).sum();
        let slope = LN_10 * (wide + h + oh);
        let mut new = at + (off / slope.max(1e-300)).max(-2.0).min(2.0);
        if !(new >= low && new <= high) {
            new = (low + high) / 2.0;
        }
        let near = (new - at).abs() < 1e-6;
        at = new;
        if near {
            break;
        }
    }
    *ph = at;
    cell.share(set, total, at, r.w, r.top, r.sum, out);
}

/// The same with pairs: Newton on the logs of the first members and the pH together, down to the lowest point of a bowl.
fn paired(set: &Set, cell: &mut Cell, total: &[f64], ph: &mut f64, out: &mut [f64], r: &mut Room) -> Result<(), i32> {
    let n = set.nf;
    let wide = n + 1;
    let at = ph.max(-1.4).min(15.4);
    cell.share(set, total, at, r.w, r.top, r.sum, out);
    for f in 0..n {
        r.logs[f] = log(total[f].max(1e-30)) - r.top[f] - log(r.sum[f]);
    }
    r.logs[n] = LN_10 * at;
    for _ in 0..80 {
        r.mat.fill(0.0);
        r.right[n] = 0.0;
        for f in 0..n {
            r.right[f] = total[f].max(1e-30);
            r.right[n] += total[f] * set.z[set.first[f] as usize];
        }
        let x = r.logs[n];
        for s in 0..set.ns {
            let (f, g) = (set.of[s] as usize, set.gave[s]);
            let c = exp((cell.base[s] + r.logs[f] + g * x).min(50.0));
            r.mat[f * wide + f] += c;
            r.mat[f * wide + n] += c * g;
            r.mat[n * wide + n] += c * g * g;
            r.right[f] -= c;
            r.right[n] -= c * g;
        }
        for (p, (a, b)) in set.ions().enumerate() {
            let (fa, fb, g) = (set.of[a] as usize, set.of[b] as usize, set.gave[a] + set.gave[b]);
            let c = exp((cell.grip[p] + cell.base[a] + cell.base[b] + r.logs[fa] + r.logs[fb] + g * x).min(50.0));
            for (f, other) in [(fa, fb), (fb, fa)] {
                r.mat[f * wide + f] += c;
                r.mat[f * wide + other] += c;
                r.mat[f * wide + n] += c * g;
                r.right[f] -= c;
            }
            r.mat[n * wide + n] += c * g * g;
            r.right[n] -= c * g;
        }
        let (h, oh) = (exp((-*cell.lng - x).min(50.0)), exp((cell.lnw - *cell.lng + x).min(50.0)));
        r.mat[n * wide + n] += h + oh;
        r.right[n] += h - oh;
        for f in 0..n {
            r.mat[n * wide + f] = r.mat[f * wide + n];
        }
        for f in 0..wide {
            r.size[f] = 1.0 / sqrt(r.mat[f * wide + f]);
        }
        for a in 0..wide {
            for b in 0..wide {
                r.mat[a * wide + b] *= r.size[a] * r.size[b];
            }
            r.right[a] *= r.size[a];
        }
        if !dense::solve(r.mat, r.right, wide, 1) {
            return Err(NO_ANSWER);
        }
        let mut most: f64 = 0.0;
        for f in 0..wide {
            r.right[f] *= r.size[f];
            most = most.max(r.right[f].abs());
        }
        if !most.is_finite() {
            return Err(NO_ANSWER);
        }
        let part = (3.0 / most.max(1e-30)).min(1.0);
        for f in 0..wide {
            r.logs[f] += r.right[f] * part;
        }
        if most < 1e-6 {
            break;
        }
    }
    *ph = r.logs[n] / LN_10;
    for s in 0..set.ns {
        out[s] = exp(cell.base[s] + r.logs[set.of[s] as usize] + set.gave[s] * r.logs[n]);
    }
    cell.tied.fill(0.0);
    for (p, (a, b)) in set.ions().enumerate() {
        let force = exp(cell.grip[p]);
        cell.tied[a] += force * out[b];
        cell.tied[b] += force * out[a];
    }
    for s in 0..set.ns {
        out[s] *= 1.0 + cell.tied[s];
        cell.tied[s] = log1p(cell.tied[s]);
    }
    Ok(())
}

/// turns: how often the ionic strength may follow, or 0 to leave it as it is.
#[allow(clippy::too_many_arguments)]
pub fn solve(
    set: &Set, cells: usize, turns: usize, each: &mut [f64], total: &[f64], ph: &mut [f64], out: &mut [f64], arena: &mut Arena,
) -> Result<i32, i32> {
    let (ns, nf, wide) = (set.ns, set.nf, set.nf + 1);
    let size = each.len() / cells.max(1);
    let mut r = Room {
        w: arena.take(ns)?, top: arena.take(nf)?, sum: arena.take(nf)?, mean: arena.take(nf)?, spread: arena.take(nf)?,
        logs: arena.take(wide)?, right: arena.take(wide)?, mat: arena.take(wide * wide)?, size: arena.take(wide)?,
    };
    let now = arena.take::<f64>(cells)?;
    for k in 0..cells {
        let mut cell = Cell::new(set, &mut each[k * size..(k + 1) * size]);
        let old = *cell.ionic;
        cell.strength(set, old);
    }
    for turn in 0..turns.max(1) {
        let mut pairs = false;
        for k in 0..cells {
            let cell = Cell::new(set, &mut each[k * size..(k + 1) * size]);
            let most = &total[k * nf..(k + 1) * nf];
            pairs |= set.ions().enumerate().any(|(p, (a, b))| {
                exp(cell.grip[p]) * most[set.of[a] as usize].max(most[set.of[b] as usize]) >= 1e-5
            });
        }
        for k in 0..cells {
            let mut cell = Cell::new(set, &mut each[k * size..(k + 1) * size]);
            let (total, c) = (&total[k * nf..(k + 1) * nf], &mut out[k * ns..(k + 1) * ns]);
            if pairs {
                paired(set, &mut cell, total, &mut ph[k], c, &mut r)?;
            } else {
                if set.np > 0 {
                    cell.tied.fill(0.0);
                }
                charges(set, &cell, total, &mut ph[k], c, &mut r);
            }
            if !ph[k].is_finite() {
                return Err(NO_ANSWER);
            }
        }
        if turns == 0 {
            break;
        }
        let mut most: f64 = 0.0;
        for k in 0..cells {
            let cell = Cell::new(set, &mut each[k * size..(k + 1) * size]);
            now[k] = cell.ionic(set, &out[k * ns..(k + 1) * ns], ph[k]);
            most = most.max((now[k] - *cell.ionic).abs());
        }
        let _ = turn;
        if most < 1e-4 {
            break;
        }
        for k in 0..cells {
            Cell::new(set, &mut each[k * size..(k + 1) * size]).strength(set, now[k]);
        }
    }
    Ok(1)
}
