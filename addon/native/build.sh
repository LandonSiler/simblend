#!/bin/sh
# Builds the compiled parts for every system. Needs Rust with the targets below, and lld. Nobody who only uses SimBlend needs it.
set -e
cd "$(dirname "$0")"
OUT=${1:-bin}; T=${CARGO_TARGET_DIR:-target}; mkdir -p "$OUT"
win="-C linker=lld-link -C link-arg=/NODEFAULTLIB -C link-arg=/ENTRY:_DllMainCRTStartup -C link-arg=/Brepro"
RUSTFLAGS="$win -C target-feature=+crt-static" cargo build --release --target x86_64-pc-windows-msvc
cp "$T/x86_64-pc-windows-msvc/release/simblend_core.dll" "$OUT/windows-x64.dll"
RUSTFLAGS="-C linker=clang -C link-arg=-nostdlib -C link-arg=-fuse-ld=lld" cargo build --release --target x86_64-unknown-linux-gnu
cp "$T/x86_64-unknown-linux-gnu/release/libsimblend_core.so" "$OUT/linux-x64.so"
ls -l "$OUT"
