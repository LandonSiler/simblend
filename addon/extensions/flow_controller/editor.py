# SPDX-License-Identifier: GPL-3.0-or-later
"""Opens a program in an editor of the user, and brings back what is saved there."""
import json
import os
import re
import shutil
import subprocess
import sys

from . import sketch

HERE = os.path.dirname(os.path.abspath(__file__))
_open = {}          # {path: (time of the file, its text)} as last seen


def _usual():
    """VS Code where it is usually installed."""
    if sys.platform == "win32":
        bases = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"), os.environ.get("ProgramFiles", r"C:\Program Files")]
        return [os.path.join(b, *row) for b in bases for row in (("Microsoft VS Code", "Code.exe"), ("VSCodium", "VSCodium.exe"),
                                                                 ("cursor", "Cursor.exe"))]
    if sys.platform == "darwin":
        return ["/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code", "/Applications/VSCodium.app/Contents/Resources/app/bin/codium"]
    return ["/usr/bin/code", "/snap/bin/code", "/usr/bin/codium"]


def find(chosen=""):
    """The editor to start, or None for whatever the computer opens such files with."""
    if chosen:
        return chosen if os.path.isfile(chosen) else shutil.which(chosen)
    found = next((p for p in _usual() if os.path.isfile(p)), None)
    if found is None and sys.platform != "win32":
        found = shutil.which("code") or shutil.which("codium")
    return found


def path_for(base, name, language):
    """The file of a program. Arduino wants a sketch in a folder of the same name."""
    title = re.sub(r"\W+", "_", name).strip("_") or "program"
    if language == 'ARDUINO':
        return os.path.join(base, title, title + ".ino")
    return os.path.join(base, title + "_py", "main.py")


def write(path, code, language, board):
    """Put a program where an editor can open it, with settings that let VS Code know the functions of the board."""
    os.makedirs(os.path.join(os.path.dirname(path), ".vscode"), exist_ok=True)
    save(path, code)
    if language == 'ARDUINO':
        facts = {"c_cpp_properties.json": {"version": 4, "configurations": [{
            "name": "SimBlend Controller", "includePath": ["${workspaceFolder}/**", sketch.HERE], "defines": [m[2:] for m in sketch._marks(board)],
            "forcedInclude": [os.path.join(sketch.HERE, "Arduino.h")], "cppStandard": "gnu++17", "intelliSenseMode": "gcc-x64"}]},
            "settings.json": {"files.associations": {"*.ino": "cpp"}}}
    else:
        facts = {"settings.json": {"python.analysis.extraPaths": [os.path.join(HERE, "micropython")],
                                   "python.analysis.diagnosticSeverityOverrides": {"reportShadowedImports": "none"}}}
    for name, value in facts.items():
        with open(os.path.join(os.path.dirname(path), ".vscode", name), "w", encoding="utf-8") as file:
            json.dump(value, file, indent=2)


def save(path, code):
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(code)
    _open[path] = os.stat(path).st_mtime_ns, code


def start(path, chosen=""):
    """Open the file. Raises OSError when nothing can."""
    program, folder = find(chosen), os.path.dirname(path)
    if program:
        name = os.path.basename(program).lower()
        many = any(word in name for word in ("code", "codium", "cursor"))
        subprocess.Popen([program, folder, path] if many else [program, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=sys.platform != "win32")
    elif sys.platform == "win32":
        try:
            os.startfile(path)      # noqa: only there on Windows
        except OSError:             # nothing is set up for this kind of file
            subprocess.Popen(["notepad.exe", path])
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)


def changed(path):
    """The new text of a file that was saved elsewhere, or None."""
    try:
        when = os.stat(path).st_mtime_ns
        if path in _open and _open[path][0] == when:
            return None
        with open(path, encoding="utf-8-sig", errors="replace") as file:
            code = file.read().replace("\r\n", "\n")
    except OSError:         # an editor may be right in the middle of saving
        return None
    old = _open.get(path, (0, None))[1]
    _open[path] = when, code
    return code if code != old else None
