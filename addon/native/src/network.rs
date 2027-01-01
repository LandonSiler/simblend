// SPDX-License-Identifier: GPL-3.0-or-later
//! Networks of pipes or wires, as in solver.py: drop = h(flow) on every branch, and no flow is lost at a node.

use crate::arena::Arena;
use crate::plan::{self, Plan};
use crate::NO_ANSWER;
use core::f64::consts::PI;
use libm::{log10, pow};

pub struct Net<'a> {
    pub fluid: bool,
    pub n: usize,
    pub m: usize,
    /// from, to, a, b, offset, most, least, gain of each branch
    pub rows: &'a [f64],
    pub pipe_at: &'a [i32],
    /// length, diameter, roughness of each pipe
    pub pipe: &'a [f64],
    pub density: f64,
    pub viscosity: f64,
}

fn clip(x: f64, least: f64, most: f64) -> f64 {
    x.max(least).min(most)
}

impl Net<'_> {
    /// Whether all numbers of nodes and branches exist.
    pub fn sound(&self) -> bool {
        self.rows.chunks_exact(8).all(|r| r[..2].iter().all(|&k| k >= 0.0 && k < self.n as f64 && k == k as usize as f64))
            && self.pipe_at.iter().all(|&k| k >= 0 && (k as usize) < self.m)
    }

    fn wall(&self) -> f64 {
        if self.fluid { 1e13 } else { 1e9 }
    }

    fn tiny(&self) -> f64 {
        if self.fluid { 1e-12 } else { 2e-6 }
    }

    fn floor(&self) -> f64 {
        if self.fluid { 1e3 } else { 1e-9 }
    }

    /// Darcy-Weisbach with the friction factor of Colebrook, as solver.pipe_drop.
    fn pipe_drop(&self, q: f64, pipe: &[f64]) -> f64 {
        let (length, dia, rough) = (pipe[0], pipe[1], pipe[2]);
        let area = PI * dia * dia / 4.0;
        let size = q.abs();
        let re = (self.density * size / area * dia / self.viscosity).max(1e-12);
        let mix = clip((re - 2000.0) / 2000.0, 0.0, 1.0);
        let laminar = 128.0 * self.viscosity * length / (PI * dia * dia * dia * dia) * size;
        let mut out = (1.0 - mix) * laminar;
        if mix > 0.0 {
            let ret = re.max(4000.0);
            let mut x = -2.0 * log10(rough / (3.7 * dia) + 5.74 / pow(ret, 0.9));
            for _ in 0..3 {
                x = -2.0 * log10(rough / (3.7 * dia) + 2.51 * x / ret);
            }
            let speed = size / area;
            out += mix * (length / (x * x) / dia * self.density / 2.0 * speed * speed);
        }
        if q < 0.0 { -out } else if q > 0.0 { out } else { 0.0 }
    }

    /// The drop over every branch at these flows.
    fn drop(&self, q: &[f64], out: &mut [f64]) {
        let wall = self.wall();
        for ((h, &q), r) in out.iter_mut().zip(q).zip(self.rows.chunks_exact(8)) {
            *h = r[2] * q + r[3] * q * q.abs() + r[4];
            if q > r[5] {
                *h += wall * (q - r[5]);
            }
            if q < r[6] {
                *h += wall * (q - r[6]);
            }
        }
        for (&k, pipe) in self.pipe_at.iter().zip(self.pipe.chunks_exact(3)) {
            out[k as usize] += self.pipe_drop(q[k as usize], pipe);
        }
    }

    fn ends<'a>(&self, arena: &mut Arena<'a>) -> Result<(&'a mut [i32], &'a mut [i32]), i32> {
        let (i, j) = (arena.take::<i32>(self.m)?, arena.take::<i32>(self.m)?);
        for ((i, j), r) in i.iter_mut().zip(j.iter_mut()).zip(self.rows.chunks_exact(8)) {
            (*i, *j) = (r[0] as i32, r[1] as i32);
        }
        Ok((i, j))
    }
}

/// The equations of the free nodes: what joins two of them, and what holds each of them to something known.
///
/// Both are sums of positive numbers as long as no branch has a gain, and stay so while nodes are taken out. So
/// nothing cancels, even with resistances from microohms to gigaohms side by side.
struct Matrix<'a> {
    join: &'a mut [f64],
    hold: &'a mut [f64],
    pivot: &'a mut [f64],
}

impl<'a> Matrix<'a> {
    fn new(plan: &Plan, arena: &mut Arena<'a>) -> Result<Self, i32> {
        Ok(Matrix { join: arena.take(plan.rows.len())?, hold: arena.take(plan.free)?, pivot: arena.take(plan.free)? })
    }

    /// w: the slope of each branch, upside down.
    fn fill(&mut self, net: &Net, plan: &Plan, i: &[i32], j: &[i32], w: &[f64], more: f64) {
        self.join.fill(0.0);
        self.hold.fill(more);
        for (k, r) in net.rows.chunks_exact(8).enumerate() {
            let (a, b, gain) = (plan.spot[i[k] as usize], plan.spot[j[k] as usize], r[7]);
            let (w, across) = (w[k], w[k] * gain);
            if a == b {
                if a >= 0 {
                    self.hold[a as usize] += w * (gain - 1.0) * (gain - 1.0);
                }
            } else if plan.slot[k] >= 0 {
                self.join[plan.slot[k] as usize] += across;
                if gain != 1.0 {
                    self.hold[a as usize] += across * (gain - 1.0);
                    self.hold[b as usize] += w - across;
                }
            } else if a >= 0 {
                self.hold[a as usize] += across * gain;
            } else if b >= 0 {
                self.hold[b as usize] += w;
            }
        }
    }

    /// Take out one node after the other.
    fn factor(&mut self, plan: &Plan) -> Result<(), i32> {
        for k in 0..plan.free {
            let (from, to) = (plan.start[k] as usize, plan.start[k + 1] as usize);
            let held = self.hold[k];
            let pivot = held + self.join[from..to].iter().sum::<f64>();
            if !(pivot > 0.0 && pivot < f64::INFINITY) {
                return Err(NO_ANSWER);
            }
            self.pivot[k] = pivot;
            for x in from..to {
                let (a, share) = (plan.rows[x] as usize, self.join[x] / pivot);
                self.hold[a] += share * held;
                let mut y = plan.start[a] as usize;
                for z in x + 1..to {
                    let b = plan.rows[z];
                    while plan.rows[y] != b {
                        y += 1;
                    }
                    self.join[y] += share * self.join[z];
                }
            }
        }
        Ok(())
    }

    fn solve(&self, plan: &Plan, x: &mut [f64]) {
        for k in 0..plan.free {
            let here = x[k] / self.pivot[k];
            if here != 0.0 {
                for y in plan.start[k] as usize..plan.start[k + 1] as usize {
                    x[plan.rows[y] as usize] += self.join[y] * here;
                }
            }
        }
        for k in (0..plan.free).rev() {
            let mut sum = x[k];
            for y in plan.start[k] as usize..plan.start[k + 1] as usize {
                sum += self.join[y] * x[plan.rows[y] as usize];
            }
            x[k] = sum / self.pivot[k];
        }
    }
}

#[allow(clippy::too_many_arguments)]
pub fn newton(
    net: &Net, known: &[u8], head: &mut [f64], q: &mut [f64], seep: &mut [f64], store: &mut [i32], arena: &mut Arena,
) -> Result<i32, i32> {
    let m = net.m;
    let (i, j) = net.ends(arena)?;
    let plan = plan::of(store, i, j, known, true, arena)?;
    let mut mat = Matrix::new(&plan, arena)?;
    let (h, d, h2, h3) = (arena.take::<f64>(m)?, arena.take::<f64>(m)?, arena.take::<f64>(m)?, arena.take::<f64>(m)?);
    let (w, rest, near) = (arena.take::<f64>(m)?, arena.take::<f64>(m)?, arena.take::<f64>(m)?);
    let x = arena.take::<f64>(plan.free)?;
    let row = |k: usize| &net.rows[8 * k..8 * k + 8];
    let scale = if net.fluid { 1e-3 } else { 1.0 };
    for k in 0..m {
        q[k] = clip(q[k], row(k)[6], row(k)[5]);
    }
    let mut ok = 0;
    for step in 0..300 {
        net.drop(q, h);
        for k in 0..m {
            d[k] = q[k].abs() * 1e-4 + scale * 1e-7;
            if !net.fluid && !(row(k)[7] * head[i[k] as usize] - head[j[k] as usize] >= h[k]) {
                d[k] = -d[k]; // the side of a sharp corner that the last potentials push toward
            }
            near[k] = q[k] + d[k];
        }
        net.drop(near, h2);
        if net.fluid {
            for k in 0..m {
                near[k] = q[k] - d[k];
            }
            net.drop(near, h3);
        }
        x.fill(0.0);
        for k in 0..m {
            let slope = if net.fluid { (h2[k] - h3[k]) / (2.0 * d[k]) } else { (h2[k] - h[k]) / d[k] };
            w[k] = 1.0 / slope.max(net.floor());
            rest[k] = q[k] - w[k] * h[k];
            let (a, b, gain) = (i[k] as usize, j[k] as usize, row(k)[7]);
            let across = w[k] * gain;
            let (sa, sb) = (plan.spot[a], plan.spot[b]);
            if sa >= 0 {
                x[sa as usize] += if sb < 0 { across * head[b] } else { 0.0 } - rest[k] * gain;
            }
            if sb >= 0 {
                x[sb as usize] += if sa < 0 { across * head[a] } else { 0.0 } + rest[k];
            }
        }
        if plan.free > 0 {
            mat.fill(net, &plan, i, j, w, 0.0);
            mat.factor(&plan)?;
            mat.solve(&plan, x);
            for (h, &s) in head.iter_mut().zip(plan.spot) {
                if s >= 0 {
                    *h = x[s as usize];
                }
            }
        }
        let (mut change, mut total) = (0.0, 0.0);
        for k in 0..m {
            let target = rest[k] + w[k] * (row(k)[7] * head[i[k] as usize] - head[j[k] as usize]);
            change += (target - q[k]).abs();
            total += target.abs();
            near[k] = target;
        }
        if !f64::is_finite(total) {
            return Err(NO_ANSWER);
        }
        if change <= 1e-7 * total + scale * 1e-9 && (step > 1 || net.fluid) || step > 11 && change <= net.tiny() {
            q.copy_from_slice(near);
            ok = 1;
            break;
        }
        // Limits can make plain steps bounce; shorter steps settle that.
        let damp = if step < 15 { 1.0 } else if step < 60 { 0.6 } else { 0.3 };
        for k in 0..m {
            q[k] += damp * (near[k] - q[k]);
        }
    }
    for k in 0..m {
        seep[k] = q[k] - clip(q[k], row(k)[6], row(k)[5]);
    }
    Ok(ok)
}

#[allow(clippy::too_many_arguments)]
pub fn facing(
    net: &Net, known: &[u8], head: &[f64], q: &[f64], skip: &[u8], out: &mut [f64], store: &mut [i32], arena: &mut Arena,
) -> Result<i32, i32> {
    let m = net.m;
    let (i, j) = net.ends(arena)?;
    let plan = plan::of(store, i, j, known, false, arena)?;
    let mut mat = Matrix::new(&plan, arena)?;
    let d = arena.take::<f64>(m)?;
    let (h, h2, near, w) = (arena.take::<f64>(m)?, arena.take::<f64>(m)?, arena.take::<f64>(m)?, arena.take::<f64>(m)?);
    net.drop(q, h);
    for k in 0..m {
        d[k] = q[k].abs() * 1e-4 + 1e-7;
        if !(net.rows[8 * k + 7] * head[i[k] as usize] - head[j[k] as usize] >= h[k]) {
            d[k] = -d[k];
        }
        near[k] = q[k] + d[k];
    }
    net.drop(near, h2);
    for k in 0..m {
        w[k] = if skip[k] != 0 { 0.0 } else { 1.0 / ((h2[k] - h[k]) / d[k]).max(net.floor()) };
    }
    mat.fill(net, &plan, i, j, w, 1e-9);
    mat.factor(&plan)?;
    // The inverse, but only where the factors have terms: that is all its diagonal needs (Takahashi)
    let (inverse, own) = (arena.take::<f64>(plan.rows.len())?, arena.take::<f64>(plan.free)?);
    for k in (0..plan.free).rev() {
        let (from, to) = (plan.start[k] as usize, plan.start[k + 1] as usize);
        for x in from..to {
            let (a, share) = (plan.rows[x] as usize, mat.join[x] / mat.pivot[k]);
            inverse[x] += own[a] * share;
            let mut y = plan.start[a] as usize;
            for z in x + 1..to {
                let b = plan.rows[z];
                while plan.rows[y] != b {
                    y += 1;
                }
                inverse[z] += inverse[y] * share;
                inverse[x] += inverse[y] * mat.join[z] / mat.pivot[k];
            }
        }
        own[k] = (1.0 + (from..to).map(|x| mat.join[x] * inverse[x]).sum::<f64>()) / mat.pivot[k];
    }
    for (o, &s) in out.iter_mut().zip(plan.spot) {
        *o = if s >= 0 { own[s as usize] } else { 0.0 };
        if *o > 1e7 {
            *o = f64::INFINITY;
        }
    }
    Ok(1)
}
