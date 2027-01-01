// SPDX-License-Identifier: GPL-3.0-or-later
//! The order in which the nodes of a network are taken out of its equations, so that few new terms come up.
//!
//! Circuits and pipes are close to trees, so with a good order the work grows with the number of parts, not with its
//! cube. The order depends on the wiring alone. The caller keeps it, and it is found anew when the wiring has changed.

use crate::arena::Arena;
use crate::MORE_ROOM;

const MARK: i32 = 0x53424c31;
const HEAD: usize = 6;

pub struct Plan<'a> {
    /// where a node comes in the order, or -1 if its potential is known. One of each group that nothing holds counts as known
    pub spot: &'a [i32],
    /// where the terms of each column begin
    pub start: &'a [i32],
    /// their rows, as places in the order, growing
    pub rows: &'a [i32],
    /// the term that a branch adds to, or -1
    pub slot: &'a [i32],
    pub free: usize,
}

/// The stored order if it fits this wiring, or else a new one. pin: give each group that floats a known node.
pub fn of<'a>(store: &'a mut [i32], i: &[i32], j: &[i32], known: &[u8], pin: bool, arena: &mut Arena) -> Result<Plan<'a>, i32> {
    let (n, m) = (known.len(), i.len());
    let fixed = HEAD + 2 * m + n;
    let same = store.len() >= fixed + n
        && store[0] == MARK && store[1] == n as i32 && store[2] == m as i32 && store[3] == pin as i32
        && store[HEAD..HEAD + m] == *i && store[HEAD + m..HEAD + 2 * m] == *j
        && store[HEAD + 2 * m..fixed].iter().zip(known).all(|(a, &b)| *a == b as i32);
    if !same {
        make(store, i, j, known, pin, arena.child())?;
    }
    let (free, terms) = (store[4] as usize, store[5] as usize);
    let (spot, rest) = store[fixed + n..].split_at(n);
    let (start, rest) = rest.split_at(free + 1);
    let (rows, rest) = rest.split_at(terms);
    Ok(Plan { spot, start, rows, slot: &rest[..m], free })
}

fn root(group: &mut [i32], mut k: usize) -> usize {
    while group[k] as usize != k {
        group[k] = group[group[k] as usize];
        k = group[k] as usize;
    }
    k
}

fn make(store: &mut [i32], i: &[i32], j: &[i32], known: &[u8], pin: bool, mut arena: Arena) -> Result<(), i32> {
    let (n, m) = (known.len(), i.len());
    let held = arena.take::<i32>(n)?;
    for (h, &k) in held.iter_mut().zip(known) {
        *h = (k != 0) as i32;
    }
    if pin {
        let group = arena.take::<i32>(n)?;
        for (k, g) in group.iter_mut().enumerate() {
            *g = k as i32;
        }
        for (&a, &b) in i.iter().zip(j) {
            let (a, b) = (root(group, a as usize), root(group, b as usize));
            group[a.max(b)] = a.min(b) as i32; // so the first node of a group stands for it
        }
        let ok = arena.take::<u8>(n)?;
        for k in 0..n {
            if known[k] != 0 {
                ok[root(group, k)] = 1;
            }
        }
        for k in 0..n {
            if group[k] as usize == k && ok[k] == 0 {
                held[k] = 1;
            }
        }
    }
    // The neighbors of every free node, sorted and without doubles
    let degree = arena.take::<i32>(n)?;
    let joins = |k: usize| (i[k] as usize, j[k] as usize);
    for k in 0..m {
        let (a, b) = joins(k);
        if a != b && held[a] == 0 && held[b] == 0 {
            degree[a] += 1;
            degree[b] += 1;
        }
    }
    let free = held.iter().filter(|&&h| h == 0).count();
    let (spot, order, spare) = (arena.take::<i32>(n)?, arena.take::<i32>(free)?, arena.take::<i32>(n)?);
    let mut piles = Piles { first: arena.take::<i32>(n + 1)?, next: arena.take::<i32>(n)?, before: arena.take::<i32>(n)? };
    let (at, room, size) = (arena.take::<u32>(n)?, arena.take::<u32>(n)?, arena.take::<u32>(n)?);
    let mut lists = Lists { at, room, size, pool: arena.rest(), used: 0 };
    for a in 0..n {
        lists.room[a] = degree[a] as u32;
        lists.at[a] = lists.give(degree[a] as usize)?;
    }
    for k in 0..m {
        let (a, b) = joins(k);
        if a != b && held[a] == 0 && held[b] == 0 {
            lists.push(a, b as i32);
            lists.push(b, a as i32);
        }
    }
    for a in 0..n {
        lists.tidy(a);
    }
    // Take out the node with the fewest neighbors, and join these to each other, until none is left
    spot.fill(-1);
    piles.first.fill(-1);
    for a in (0..n).rev() {
        if held[a] == 0 {
            piles.put(a, lists.size[a] as usize);
        }
    }
    let mut low = 0;
    let mut terms = 0;
    for turn in 0..free {
        while piles.first[low] < 0 {
            low += 1;
        }
        let a = piles.first[low] as usize;
        piles.take(a, low);
        spot[a] = turn as i32;
        order[turn] = a as i32;
        let many = lists.size[a] as usize;
        terms += many;
        for x in 0..many {
            let b = lists.of(a)[x] as usize;
            let old = lists.size[b] as usize;
            // what b is joined to now: its own neighbors and those of a, but neither a nor b
            let mut size = 0;
            {
                let (one, two) = (lists.of(a), lists.of(b));
                let (mut p, mut q) = (0, 0);
                while p < one.len() || q < two.len() {
                    let u = if p < one.len() { one[p] } else { i32::MAX };
                    let v = if q < two.len() { two[q] } else { i32::MAX };
                    let w = u.min(v);
                    p += (u == w) as usize;
                    q += (v == w) as usize;
                    if w != a as i32 && w != b as i32 {
                        spare[size] = w;
                        size += 1;
                    }
                }
            }
            if size > lists.room[b] as usize {
                lists.room[b] = size as u32;
                lists.at[b] = lists.give(size)?;
            }
            lists.set(b, &spare[..size]);
            if size != old {
                piles.take(b, old);
                piles.put(b, size);
                low = low.min(size);
            }
        }
    }
    // Write it down
    let fixed = HEAD + 2 * m + n;
    let need = fixed + 2 * n + free + 1 + terms + m;
    if need > store.len() || need > i32::MAX as usize {
        return Err(MORE_ROOM);
    }
    store[0] = 0; // not good until all of it is there
    store[HEAD..HEAD + m].copy_from_slice(i);
    store[HEAD + m..HEAD + 2 * m].copy_from_slice(j);
    for (s, &k) in store[HEAD + 2 * m..fixed].iter_mut().zip(known) {
        *s = k as i32;
    }
    let (out_held, rest) = store[fixed..].split_at_mut(n);
    out_held.copy_from_slice(held);
    let (out_spot, rest) = rest.split_at_mut(n);
    out_spot.copy_from_slice(spot);
    let (start, rest) = rest.split_at_mut(free + 1);
    let (rows, rest) = rest.split_at_mut(terms);
    let mut at = 0;
    for turn in 0..free {
        start[turn] = at as i32;
        let list = lists.of(order[turn] as usize);
        for (r, &b) in rows[at..at + list.len()].iter_mut().zip(list) {
            *r = spot[b as usize];
        }
        rows[at..at + list.len()].sort_unstable();
        at += list.len();
    }
    start[free] = at as i32;
    for k in 0..m {
        let (a, b) = joins(k);
        rest[k] = -1;
        if a != b && held[a] == 0 && held[b] == 0 {
            let (a, b) = (spot[a].min(spot[b]), spot[a].max(spot[b]));
            let (from, to) = (start[a as usize] as usize, start[a as usize + 1] as usize);
            if let Ok(x) = rows[from..to].binary_search(&b) {
                rest[k] = (from + x) as i32;
            }
        }
    }
    (store[1], store[2], store[3], store[4], store[5]) = (n as i32, m as i32, pin as i32, free as i32, terms as i32);
    store[0] = MARK;
    Ok(())
}

/// A growing list of neighbors for every node.
struct Lists<'a> {
    at: &'a mut [u32],
    room: &'a mut [u32],
    size: &'a mut [u32],
    pool: &'a mut [i32],
    used: usize,
}

impl<'a> Lists<'a> {
    fn of(&self, a: usize) -> &[i32] {
        &self.pool[self.at[a] as usize..][..self.size[a] as usize]
    }

    fn push(&mut self, a: usize, b: i32) {
        self.pool[(self.at[a] + self.size[a]) as usize] = b;
        self.size[a] += 1;
    }

    fn tidy(&mut self, a: usize) {
        let list = &mut self.pool[self.at[a] as usize..][..self.size[a] as usize];
        list.sort_unstable();
        let mut kept = 0;
        for k in 0..list.len() {
            if k == 0 || list[k] != list[kept - 1] {
                list[kept] = list[k];
                kept += 1;
            }
        }
        self.size[a] = kept as u32;
    }

    fn set(&mut self, a: usize, list: &[i32]) {
        self.pool[self.at[a] as usize..][..list.len()].copy_from_slice(list);
        self.size[a] = list.len() as u32;
    }

    /// Another piece of the pool.
    fn give(&mut self, size: usize) -> Result<u32, i32> {
        let at = self.used;
        if size > self.pool.len() - at || at + size > i32::MAX as usize {
            return Err(MORE_ROOM);
        }
        self.used += size;
        Ok(at as u32)
    }
}

/// Nodes by how many neighbors they have.
struct Piles<'a> {
    first: &'a mut [i32],
    next: &'a mut [i32],
    before: &'a mut [i32],
}

impl Piles<'_> {
    fn put(&mut self, a: usize, pile: usize) {
        let old = self.first[pile];
        self.next[a] = old;
        self.before[a] = -1;
        if old >= 0 {
            self.before[old as usize] = a as i32;
        }
        self.first[pile] = a as i32;
    }

    fn take(&mut self, a: usize, pile: usize) {
        let (b, c) = (self.before[a], self.next[a]);
        if b >= 0 { self.next[b as usize] = c } else { self.first[pile] = c }
        if c >= 0 { self.before[c as usize] = b }
    }
}
