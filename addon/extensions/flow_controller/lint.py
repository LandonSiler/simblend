# SPDX-License-Identifier: GPL-3.0-or-later
"""Finds mistakes in a program before it runs: [(line, "error" or "warning", message)]."""
import re

from . import sketch

_kept = {}


def script(code):
    """What is wrong with a MicroPython program."""
    try:
        import ast
        tree = ast.parse(code, "main.py")
    except SyntaxError as err:
        return [(err.lineno or 1, "error", (err.msg or "Not valid Python").capitalize())]
    except ValueError as err:
        return [(1, "error", str(err))]
    try:
        from pyflakes import checker, messages
    except ImportError:
        return []
    serious = (messages.UndefinedName, messages.UndefinedLocal, messages.ReturnOutsideFunction, messages.YieldOutsideFunction,
               messages.ContinueOutsideLoop, messages.BreakOutsideLoop, messages.DuplicateArgument)
    found = checker.Checker(tree, "main.py", builtins={"const"}).messages
    return sorted({(m.lineno, "error" if isinstance(m, serious) else "warning", (m.message % m.message_args)) for m in found})


def quick(language, code):
    """The mistakes that show without a compiler."""
    key = language, code
    if key not in _kept:
        if len(_kept) > 60:
            _kept.clear()
        if language == 'MICROPYTHON':
            _kept[key] = script(code)
        else:
            rows, plain = [(line, "error", text) for line, text in sketch.missing(code)], sketch._plain(code)
            for name in ("setup", "loop"):
                if not re.search(rf"\bvoid\s+{name}\s*\(", plain):
                    rows.append((1, "error", f"A sketch needs a function void {name}()"))
            _kept[key] = rows
    return _kept[key]
