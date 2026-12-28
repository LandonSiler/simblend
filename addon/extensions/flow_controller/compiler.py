# SPDX-License-Identifier: GPL-3.0-or-later
"""Fetches a free C++ compiler for people who have none: Zig, from the Python package index."""
import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
import threading
import urllib.request
import zipfile

INDEX = "https://pypi.org/pypi/ziglang/json"
now = {'busy': False, 'share': 0.0, 'text': "", 'stop': False}


def _fits(name):
    machine = platform.machine().lower()
    arm = machine in {"arm64", "aarch64"}
    if sys.platform == "win32":
        return name.endswith("win_arm64.whl" if arm else "win_amd64.whl")
    if sys.platform == "darwin":
        return "macosx" in name and name.endswith("arm64.whl" if arm else "x86_64.whl")
    return "manylinux" in name and ("aarch64" if arm else "x86_64") in name


def _fetch(folder):
    part = None
    try:
        with urllib.request.urlopen(INDEX, timeout=30) as page:
            facts = json.load(page)
        row = next((r for r in facts['urls'] if _fits(r['filename'])), None)
        if row is None:
            raise OSError("there is no Zig for this kind of computer")
        if not row['url'].startswith("https://files.pythonhosted.org/"):
            raise OSError("the package index named an unknown place")
        os.makedirs(folder, exist_ok=True)
        handle, part = tempfile.mkstemp(dir=folder, suffix=".part")
        check, size = hashlib.sha256(), 0
        with os.fdopen(handle, "wb") as file, urllib.request.urlopen(row['url'], timeout=60) as page:
            while block := page.read(1 << 18):
                if now['stop']:
                    raise OSError("stopped")
                file.write(block)
                check.update(block)
                size += len(block)
                now['share'] = size / max(row['size'], 1)
        if check.hexdigest() != row['digests']['sha256']:
            raise OSError("the download is damaged")
        now['text'] = "Unpacking"
        fresh, home = os.path.join(folder, "zig-new"), os.path.join(folder, "compiler")
        shutil.rmtree(fresh, ignore_errors=True)
        with zipfile.ZipFile(part) as pack:
            root = os.path.realpath(fresh)
            for name in pack.namelist():
                if not os.path.realpath(os.path.join(fresh, name)).startswith(root + os.sep):
                    raise OSError("the package holds a file with a wrong path")
            pack.extractall(fresh)
        if sys.platform != "win32":
            os.chmod(os.path.join(fresh, "ziglang", "zig"), 0o755)
        shutil.rmtree(home, ignore_errors=True)
        os.replace(fresh, home)
        now['text'] = ""
    except Exception as err:       # the network, the disk, or an answer of another shape
        now['text'] = f"That did not work: {err}"
    finally:
        if part and os.path.exists(part):
            os.remove(part)
        now['busy'] = False


def fetch(folder):
    if not now['busy']:
        now.update(busy=True, share=0.0, text="Downloading", stop=False)
        threading.Thread(target=_fetch, args=(folder,), daemon=True).start()
