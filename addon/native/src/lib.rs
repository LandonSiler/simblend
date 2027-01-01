// SPDX-License-Identifier: GPL-3.0-or-later
//! The heavy calculations of SimBlend, called from core.py through ctypes.
//!
//! It knows nothing of Python or Blender, and needs nothing of the system: all memory comes from the caller. So one
//! file works with every Blender. Everything here has a twin in Python (solver.py, reactor.py, geometry.py, anchor.py, look.py, tags.py), which is used where
//! this can't run, and the tests compare the two.
#![no_std]
#![allow(unknown_lints, suspicious_runtime_symbol_definitions)]

mod arena;
mod dense;
mod network;
mod plan;
mod shape;
mod water;

use arena::Arena;
use core::slice::{from_raw_parts, from_raw_parts_mut};

/// Raised with every change of a function that Python calls.
const VERSION: i32 = 2;

/// What the functions return besides 0 and 1.
pub const MORE_ROOM: i32 = -1; // the working memory is too small
pub const NO_ANSWER: i32 = -2; // let Python try
pub const WRONG_INPUT: i32 = -3;

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    // Only a mistake in here leads to this. The tests run with random input to rule that out.
    #[cfg(target_arch = "x86_64")]
    unsafe {
        core::arch::asm!("ud2", options(noreturn))
    }
    #[cfg(not(target_arch = "x86_64"))]
    loop {}
}

/// The Microsoft linker wants to see this name when there are floating point numbers.
#[cfg(windows)]
#[no_mangle]
pub static _fltused: i32 = 0;

#[cfg(windows)]
#[no_mangle]
pub extern "system" fn _DllMainCRTStartup(_: *const u8, _: u32, _: *const u8) -> i32 {
    1
}

#[no_mangle]
pub extern "C" fn sb_version() -> i32 {
    VERSION
}

/// Potentials and flows of a network. rows: 8 numbers for each branch, as in solver.Network.branch.
///
/// Returns 1 if it settled, 0 if not, or one of the codes above.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_newton(
    fluid: i32, n: i32, m: i32, rows: *const f64, pipes: i32, pipe_at: *const i32, pipe: *const f64, density: f64,
    viscosity: f64, known: *const u8, head: *mut f64, q: *mut f64, seep: *mut f64, plan: *mut i32, plan_room: i32,
    work: *mut u8, room: usize,
) -> i32 {
    if n < 1 || m < 1 || pipes < 0 || plan_room < 0 {
        return WRONG_INPUT;
    }
    let (n, m, pipes) = (n as usize, m as usize, pipes as usize);
    let net = network::Net {
        fluid: fluid != 0, n, m, rows: from_raw_parts(rows, 8 * m), pipe_at: from_raw_parts(pipe_at, pipes),
        pipe: from_raw_parts(pipe, 3 * pipes), density, viscosity,
    };
    if !net.sound() {
        return WRONG_INPUT;
    }
    let mut arena = Arena::new(work, room);
    network::newton(&net, from_raw_parts(known, n), from_raw_parts_mut(head, n), from_raw_parts_mut(q, m),
        from_raw_parts_mut(seep, m), from_raw_parts_mut(plan, plan_room as usize), &mut arena).unwrap_or_else(|e| e)
}

/// The Thevenin resistance of every node, as solver.Network.facing. skip: 1 for branches that only hold back for a moment.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_facing(
    fluid: i32, n: i32, m: i32, rows: *const f64, pipes: i32, pipe_at: *const i32, pipe: *const f64, density: f64,
    viscosity: f64, known: *const u8, head: *const f64, q: *const f64, skip: *const u8, out: *mut f64, plan: *mut i32,
    plan_room: i32, work: *mut u8, room: usize,
) -> i32 {
    if n < 1 || m < 1 || pipes < 0 || plan_room < 0 {
        return WRONG_INPUT;
    }
    let (n, m, pipes) = (n as usize, m as usize, pipes as usize);
    let net = network::Net {
        fluid: fluid != 0, n, m, rows: from_raw_parts(rows, 8 * m), pipe_at: from_raw_parts(pipe_at, pipes),
        pipe: from_raw_parts(pipe, 3 * pipes), density, viscosity,
    };
    if !net.sound() {
        return WRONG_INPUT;
    }
    let mut arena = Arena::new(work, room);
    network::facing(&net, from_raw_parts(known, n), from_raw_parts(head, n), from_raw_parts(q, m),
        from_raw_parts(skip, m), from_raw_parts_mut(out, n), from_raw_parts_mut(plan, plan_room as usize), &mut arena)
        .unwrap_or_else(|e| e)
}

/// Solves many right sides with one dense matrix, both of which are overwritten.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_dense(n: i32, columns: i32, mat: *mut f64, right: *mut f64) -> i32 {
    if n < 1 || columns < 0 {
        return WRONG_INPUT;
    }
    let (n, columns) = (n as usize, columns as usize);
    if dense::solve(from_raw_parts_mut(mat, n * n), from_raw_parts_mut(right, n * columns), n, columns) { 1 } else { NO_ANSWER }
}

/// The balances of a set of families of chemicals in many cells, as reactor.Water.solve, or .balance with turns = 0.
///
/// sizes: cells, members, families, pairs, turns. which: of, first, plus, minus, one after the other.
/// own: z, gave, heat and so on of each member. each: what belongs to each cell. See Water._native for the order.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_water(
    sizes: *const i32, which: *const i32, own: *const f64, each: *mut f64, total: *const f64, ph: *mut f64,
    out: *mut f64, work: *mut u8, room: usize,
) -> i32 {
    let sizes = from_raw_parts(sizes, 5);
    if sizes.iter().any(|&s| s < 0) || sizes[1] < 1 || sizes[2] < 1 {
        return WRONG_INPUT;
    }
    let [cells, ns, nf, np, turns] = [0, 1, 2, 3, 4].map(|k| sizes[k] as usize);
    let set = water::Set::new(ns, nf, np, from_raw_parts(which, ns + nf + 2 * np), from_raw_parts(own, 2 * ns));
    let Some(set) = set else { return WRONG_INPUT };
    let mut arena = Arena::new(work, room);
    water::solve(&set, cells, turns, from_raw_parts_mut(each, cells * (3 * ns + 2 * np + 3)),
        from_raw_parts(total, cells * nf), from_raw_parts_mut(ph, cells), from_raw_parts_mut(out, cells * ns), &mut arena)
        .unwrap_or_else(|e| e)
}

/// Evenly spaced centres along a line of m points, with two steady directions across it, as look._frames.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_frames(
    m: i32, path: *const f64, n: i32, centre: *mut f64, side: *mut f64, up: *mut f64, work: *mut u8, room: usize,
) -> i32 {
    if m < 2 || n < 2 {
        return WRONG_INPUT;
    }
    let (m, n) = (3 * m as usize, 3 * n as usize);
    shape::frames(from_raw_parts(path, m), from_raw_parts_mut(centre, n), from_raw_parts_mut(side, n), from_raw_parts_mut(up, n),
        &mut Arena::new(work, room)).unwrap_or_else(|e| e)
}

/// Where n points are along a line of m points, and how far from it, as geometry.projects.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_project(
    m: i32, path: *const f64, n: i32, points: *const f64, spot: *mut f64, gap: *mut f64, work: *mut u8, room: usize,
) -> i32 {
    if m < 2 || n < 1 {
        return WRONG_INPUT;
    }
    let (m, n) = (m as usize, n as usize);
    shape::project(from_raw_parts(path, 3 * m), from_raw_parts(points, 3 * n), from_raw_parts_mut(spot, n), from_raw_parts_mut(gap, n),
        &mut Arena::new(work, room)).unwrap_or_else(|e| e)
}

/// Moves n points along with a line of m points, as anchor._carry.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_carry(
    m: i32, rest: *const f64, now: *const f64, n: i32, points: *const f64, out: *mut f64, work: *mut u8, room: usize,
) -> i32 {
    if m < 2 || n < 1 {
        return WRONG_INPUT;
    }
    let (m, n) = (3 * m as usize, 3 * n as usize);
    shape::carry(from_raw_parts(rest, m), from_raw_parts(now, m), from_raw_parts(points, n), from_raw_parts_mut(out, n),
        &mut Arena::new(work, room)).unwrap_or_else(|e| e)
}

/// Places for n labels with so many sizes to try in all, as tags._arranged.
/// # Safety
/// The arrays must be as long as said.
#[no_mangle]
pub unsafe extern "C" fn sb_arrange(
    n: i32, labels: *const f64, tries: i32, sizes: *const f64, room_: *const f64, gap: f64, out: *mut f64, work: *mut u8, room: usize,
) -> i32 {
    if n < 1 || tries < 1 {
        return WRONG_INPUT;
    }
    let (n, tries) = (4 * n as usize, 3 * tries as usize);
    shape::arrange(from_raw_parts(labels, n), from_raw_parts(sizes, tries), from_raw_parts(room_, 4), gap, from_raw_parts_mut(out, n),
        &mut Arena::new(work, room)).unwrap_or_else(|e| e)
}

// ---- what the compiler takes for granted, and the system would give otherwise

#[cfg(windows)]
mod memory {
    use core::arch::asm;

    #[no_mangle]
    pub unsafe extern "C" fn memcpy(to: *mut u8, from: *const u8, n: usize) -> *mut u8 {
        asm!("rep movsb", inout("rcx") n => _, inout("rdi") to => _, inout("rsi") from => _, options(nostack, preserves_flags));
        to
    }

    #[no_mangle]
    pub unsafe extern "C" fn memmove(to: *mut u8, from: *const u8, n: usize) -> *mut u8 {
        if (to as usize).wrapping_sub(from as usize) >= n {
            return memcpy(to, from, n);
        }
        asm!("std", "rep movsb", "cld", inout("rcx") n => _, inout("rdi") to.wrapping_add(n).wrapping_sub(1) => _,
            inout("rsi") from.wrapping_add(n).wrapping_sub(1) => _, options(nostack));
        to
    }

    #[no_mangle]
    pub unsafe extern "C" fn memset(to: *mut u8, value: i32, n: usize) -> *mut u8 {
        asm!("rep stosb", inout("rcx") n => _, inout("rdi") to => _, in("al") value as u8, options(nostack, preserves_flags));
        to
    }

    #[no_mangle]
    pub unsafe extern "C" fn memcmp(a: *const u8, b: *const u8, n: usize) -> i32 {
        for k in 0..n {
            let (x, y) = (core::ptr::read_volatile(a.add(k)), core::ptr::read_volatile(b.add(k)));
            if x != y {
                return x as i32 - y as i32;
            }
        }
        0
    }
}
