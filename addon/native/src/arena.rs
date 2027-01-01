// SPDX-License-Identifier: GPL-3.0-or-later
//! Working memory out of one piece that the caller lends.

use crate::MORE_ROOM;
use core::marker::PhantomData;
use core::mem::size_of;

/// Numbers for which zero bytes mean zero.
pub trait Plain: Copy {}
impl Plain for f64 {}
impl Plain for i32 {}
impl Plain for u32 {}
impl Plain for u8 {}

pub struct Arena<'a> {
    at: *mut u8,
    left: usize,
    lent: PhantomData<&'a mut [u8]>,
}

impl<'a> Arena<'a> {
    /// # Safety
    /// The piece must be there for as long as what is taken from it.
    pub unsafe fn new(at: *mut u8, left: usize) -> Self {
        let skip = at.align_offset(16).min(left);
        Arena { at: at.add(skip), left: left - skip, lent: PhantomData }
    }

    /// The same memory for work in between. What it gives out is free again afterwards.
    pub fn child(&mut self) -> Arena<'_> {
        Arena { at: self.at, left: self.left, lent: PhantomData }
    }

    /// All that is left, with whatever is in it.
    pub fn rest(self) -> &'a mut [i32] {
        unsafe { core::slice::from_raw_parts_mut(self.at as *mut i32, self.left / 4) }
    }

    /// So many zeros.
    pub fn take<T: Plain>(&mut self, count: usize) -> Result<&'a mut [T], i32> {
        let bytes = count.checked_mul(size_of::<T>()).and_then(|b| b.checked_add(15)).ok_or(MORE_ROOM)? & !15;
        if bytes > self.left {
            return Err(MORE_ROOM);
        }
        // Each piece is handed out once, lies inside of what was lent, and starts at a multiple of 16.
        let out = unsafe {
            core::ptr::write_bytes(self.at, 0, bytes);
            let out = core::slice::from_raw_parts_mut(self.at as *mut T, count);
            self.at = self.at.add(bytes);
            out
        };
        self.left -= bytes;
        Ok(out)
    }
}
