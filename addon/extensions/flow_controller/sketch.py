# SPDX-License-Identifier: GPL-3.0-or-later
"""Turns an Arduino sketch into a small program for this computer: finds a compiler, and compiles in the background."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arduino")
OWN = {"Arduino.h", "Servo.h", "EEPROM.h", "avr/pgmspace.h", "avr/interrupt.h", "avr/io.h", "ctype.h", "math.h", "stdarg.h", "stddef.h",
       "stdint.h", "stdio.h", "stdlib.h", "string.h", "limits.h", "float.h", "stdbool.h", "inttypes.h", "time.h", "assert.h"}
# Without optimizing, "while (1);" stays a loop and a wild pointer stays a crash, as they are on a board
FLAGS = ["-std=gnu++17", "-w", "-O0", "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics", "-fpermissive"]
HIDE = {'creationflags': 0x08000000} if sys.platform == "win32" else {}        # no black window on Windows
VERSION = "3"       # part of the name of what was compiled, so that a new Arduino.h compiles all of it again


# ---- finding a compiler

def _places():
    """Where compilers usually are when they are not on the PATH."""
    if sys.platform != "win32":
        return ["/opt/homebrew/bin/g++", "/usr/local/bin/g++", "/usr/bin/c++"]
    home, files = os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", r"C:\Program Files")
    out = [rf"C:\msys64\{kind}\bin\g++.exe" for kind in ("ucrt64", "mingw64", "clang64")]
    out += [r"C:\mingw64\bin\g++.exe", r"C:\MinGW\bin\g++.exe", r"C:\ProgramData\mingw64\mingw64\bin\g++.exe",
            r"C:\TDM-GCC-64\bin\g++.exe", os.path.join(files, "CodeBlocks", "MinGW", "bin", "g++.exe")]
    links = os.path.join(home, "Microsoft", "WinGet", "Links")
    return out + [os.path.join(links, name) for name in ("g++.exe", "zig.exe")]


def find(chosen="", own=""):
    """The command of a compiler as a list, or None. chosen: a path from the settings. own: folder of the one we fetched."""
    if chosen:
        return _command(chosen) if os.path.isfile(chosen) else None
    zig = os.path.join(own, "ziglang", "zig.exe" if sys.platform == "win32" else "zig") if own else ""
    if zig and os.path.isfile(zig):
        return _command(zig)
    for name in ("g++", "clang++", "zig"):
        path = shutil.which(name)
        if path and not (sys.platform == "win32" and name == "clang++"):        # that one needs Visual Studio beside it
            return _command(path)
    return next((_command(p) for p in _places() if os.path.isfile(p)), None)


def _command(path):
    name = os.path.basename(path).lower().removesuffix(".exe")
    return [path, "c++"] if name == "zig" else [path]


def name_of(command):
    return os.path.basename(command[0]).removesuffix(".exe") if command else ""


# ---- from .ino to C++

_BLANK = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
_FUNCTION = re.compile(r'(?:^|(?<=[;}\n]))[ \t]*((?:[A-Za-z_][\w:]*(?:<[^<>;{}()]*>)?[ \t\n*&]+)+)([A-Za-z_]\w*)[ \t\n]*\(([^(){};]*)\)[ \t\n]*(?=\{)')
_WORDS = {"if", "for", "while", "switch", "else", "return", "do", "struct", "class", "enum", "union", "namespace", "new", "case", "typedef", "extern"}


def _plain(code):
    """The code with comments and text blanked out, every letter in its place."""
    return _BLANK.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), code)


def functions(code):
    """[(where it begins, how to declare it)] of the functions outside of any braces, but for setup and loop."""
    plain = _plain(code)
    plain = re.sub(r"(?m)^[ \t]*#(?:[^\n\\]|\\\n|\\.)*", lambda m: re.sub(r"[^\n]", " ", m.group()), plain)
    deep, level = [], 0
    for c in plain:
        level -= c == "}"
        deep.append(level)
        level += c == "{"
    out = []
    for m in _FUNCTION.finditer(plain):
        kind, name, takes = " ".join(m.group(1).split()), m.group(2), " ".join(m.group(3).split())
        if deep[m.start(2)] or set(re.findall(r"\w+", kind)) & _WORDS or name in _WORDS or "::" in kind + name:
            continue
        takes = re.sub(r"\s*=[^,]*", "", takes)
        out.append((m.start(1), f"{kind} {name}({takes});"))
    return out


def translate(code, name="sketch.ino"):
    """C++ from a sketch: with Arduino.h on top and all functions declared before the first one."""
    found = functions(code)
    first = min((at for at, _text in found), default=0)
    line = code.count("\n", 0, first) + 1
    first = code.rfind("\n", 0, first) + 1
    head = f'#include "Arduino.h"\n#line 1 "{name}"\n'
    if not found:
        return head + code + "\n"
    return f"{head}{code[:first]}\n" + "\n".join(text for _at, text in found) + f'\n#line {line} "{name}"\n{code[first:]}\n'


def missing(code):
    """[(line, message)] of libraries that are not here."""
    out = []
    for m in re.finditer(r'(?m)^[ \t]*#[ \t]*include[ \t]*[<"]([^>"]+)[>"]', re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group()), code, flags=re.S)):
        if m.group(1) not in OWN:
            out.append((code.count("\n", 0, m.start(1)) + 1, f"The library {m.group(1)} is not simulated. Here are Servo.h and EEPROM.h, "
                                                              "and all that Arduino has built in for pins, time and Serial"))
    return out


_SAYS = re.compile(r"^(?:.*[/\\])?sketch\.ino:(\d+)(?::(\d+))?: (?:fatal )?(error|warning): (.*)$")


def complaints(text):
    """[(line, "error" or "warning", message)] of what a compiler said."""
    out = []
    for row in text.splitlines():
        m = _SAYS.match(row.strip())
        if m:
            said = re.sub(r" \[-W[\w+=-]*\]$", "", m.group(4)).replace("‘", "'").replace("’", "'")
            out.append((int(m.group(1)), m.group(3), said[0].upper() + said[1:]))
    return list(dict.fromkeys(out))


# ---- compiling

class Built:
    """A sketch on its way to a program. ready: whether it is done. path: the program, or None after a failure."""

    def __init__(self):
        self.ready, self.path, self.found, self.text = False, None, [], ""
        self.done = threading.Event()


_built, _lock = {}, threading.Lock()


def key_of(code, board, command):
    return hashlib.sha256("\0".join((VERSION, code, board, *command)).encode()).hexdigest()[:24]


def _run(command, folder, seconds=240):
    env = {**os.environ, "LC_ALL": "C"}
    if name_of(command) == "zig":
        env.update(ZIG_GLOBAL_CACHE_DIR=os.path.join(folder, "zig"), ZIG_LOCAL_CACHE_DIR=os.path.join(folder, "zig"))
    return subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=seconds, env=env, cwd=folder,
                          stdin=subprocess.DEVNULL, **HIDE)


def _marks(board):
    family = {"NODEMCU": "ESP8266", "D1MINI": "ESP8266", "C3MINI": "C3"}.get(board, board)      # as Arduino.h names its pins
    return [f"-DFLOW_{family}", "-DARDUINO=10819"] + (["-D__AVR__"] if board in {"UNO", "NANO", "MEGA"} else [])


def _compile(built, code, board, command, folder, target):
    try:
        found = missing(code)
        if found:
            built.found = [(line, "error", text) for line, text in found]
            return
        os.makedirs(folder, exist_ok=True)
        source = os.path.join(folder, f"{os.path.basename(target).removesuffix('.exe')}.cpp")
        with open(source, "w", encoding="utf-8", newline="\n") as file:
            file.write(translate(code))
        flags = [*FLAGS, *_marks(board), "-I", HERE]
        zig, link = name_of(command) == "zig", []
        if zig:
            flags.remove("-fpermissive")
            link = ["-nostdlib++"]
        elif sys.platform == "win32":
            link = ["-static"]          # so that it runs without the files of the compiler
        # The board itself stays the same, so it is compiled once
        half = os.path.join(folder, f"board-{hashlib.sha256(repr((VERSION, board, command, os.path.getmtime(os.path.join(HERE, 'board.cpp')))).encode()).hexdigest()[:16]}.o")
        if not os.path.isfile(half):
            done = _run([*command, *flags, "-O1", "-c", os.path.join(HERE, "board.cpp"), "-o", half + ".new"], folder)
            if done.returncode:
                built.text = f"The compiler could not make the board: {done.stderr.strip()[-600:]}"
                return
            os.replace(half + ".new", half)
        done = _run([*command, *flags, source, half, *link, "-o", target + ".new"], folder)
        built.found = complaints(done.stderr)
        if done.returncode:
            if not any(kind == "error" for _line, kind, _text in built.found):
                text = done.stderr
                built.text = "The sketch needs both setup() and loop()" if re.search(r"undefined.*(setup|loop)\b", text, re.S) else \
                    f"The compiler failed: {text.strip()[-600:]}"
            return
        os.replace(target + ".new", target)
        built.path = target
    except subprocess.TimeoutExpired:
        built.text = "The compiler took more than 4 minutes, so it was stopped"
    except OSError as err:
        built.text = f"The compiler did not start: {err}"
    finally:
        built.ready = True
        built.done.set()


def build(code, board, command, folder):
    """Start compiling, unless that was done before. Returns a Built, which may not be ready yet."""
    key = key_of(code, board, command)
    with _lock:
        built = _built.get(key)
        if built is None:
            built = _built[key] = Built()
            target = os.path.join(folder, f"{key}.exe" if sys.platform == "win32" else key)
            if os.path.isfile(target):
                built.path, built.ready = target, True
                built.done.set()
            else:
                threading.Thread(target=_compile, args=(built, code, board, command, folder, target), daemon=True).start()
    return built


def inspect(code, board, command, folder):
    """Let the compiler only read a sketch, to find mistakes and doubtful places. Returns a Built that gets no path."""
    built = Built()

    def look():
        path = os.path.join(folder, f"look-{hashlib.sha256((board + code).encode()).hexdigest()[:16]}.cpp")
        try:
            os.makedirs(folder, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as file:
                file.write(translate(code))
            flags = [f for f in FLAGS if f not in {"-w", "-O0"} and (f != "-fpermissive" or name_of(command) != "zig")]
            done = _run([*command, *flags, *_marks(board), "-Wall", "-Wextra", "-Wno-unused-parameter", "-isystem", HERE, "-fsyntax-only", path], folder, 60)
            built.found = complaints(done.stderr)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
            built.ready = True
            built.done.set()

    threading.Thread(target=look, daemon=True).start()
    return built


def busy():
    return [b for b in _built.values() if not b.ready]


def forget():
    """Compile again what failed, for example with another compiler."""
    with _lock:
        for key in [k for k, b in _built.items() if b.ready and not b.path]:
            del _built[key]


def sweep(folder, most=60):
    """Delete the oldest programs."""
    try:
        rows = sorted((e for e in os.scandir(folder) if e.is_file()), key=lambda e: e.stat().st_mtime, reverse=True)
        for entry in rows[most:]:
            os.remove(entry.path)
    except OSError:
        pass
