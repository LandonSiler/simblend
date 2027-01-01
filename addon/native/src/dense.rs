// SPDX-License-Identifier: GPL-3.0-or-later
//! Small systems of equations with a term for everything.

/// mat x = right, for many right sides at once. Rows are swapped so that it stays exact. False if there is no answer.
pub fn solve(mat: &mut [f64], right: &mut [f64], n: usize, columns: usize) -> bool {
    for k in 0..n {
        let (mut best, mut most) = (k, 0.0);
        for r in k..n {
            let size = mat[r * n + k].abs();
            if size > most {
                (best, most) = (r, size);
            }
        }
        if !(most > 0.0 && most.is_finite()) {
            return false;
        }
        if best != k {
            let (up, down) = mat.split_at_mut(best * n);
            up[k * n + k..(k + 1) * n].swap_with_slice(&mut down[k..n]);
            let (up, down) = right.split_at_mut(best * columns);
            up[k * columns..(k + 1) * columns].swap_with_slice(&mut down[..columns]);
        }
        let (up, down) = mat.split_at_mut((k + 1) * n);
        let top = &up[k * n + k..];
        let (r_up, r_down) = right.split_at_mut((k + 1) * columns);
        let r_top = &r_up[k * columns..];
        for r in 0..n - k - 1 {
            let row = &mut down[r * n + k..(r + 1) * n];
            if row[0] == 0.0 {
                continue;
            }
            let times = row[0] / top[0];
            for (a, b) in row.iter_mut().zip(top) {
                *a -= times * b;
            }
            for (a, b) in r_down[r * columns..(r + 1) * columns].iter_mut().zip(r_top) {
                *a -= times * b;
            }
        }
    }
    for k in (0..n).rev() {
        let (up, down) = right.split_at_mut((k + 1) * columns);
        let here = &mut up[k * columns..];
        for c in k + 1..n {
            let times = mat[k * n + c];
            if times != 0.0 {
                for (a, b) in here.iter_mut().zip(&down[(c - k - 1) * columns..(c - k) * columns]) {
                    *a -= times * b;
                }
            }
        }
        let d = mat[k * n + k];
        for a in here {
            *a /= d;
        }
    }
    true
}
